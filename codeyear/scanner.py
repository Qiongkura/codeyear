"""Find local git repositories and extract one year of commit data.

Everything runs against the local ``git`` binary; nothing is uploaded.
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import BinaryIO, Callable

from .languages import language_for, normalize_path

SKIP_DIRS: set[str] = {
    ".git", ".svn", ".hg",
    "node_modules", "bower_components", "dist", "build", "out", "output",
    "target", "vendor", "third_party", "third-party", "coverage", "htmlcov",
    ".next", ".nuxt", ".svelte-kit", ".parcel-cache", ".turbo",
    "__pycache__", ".venv", "venv", "env", "site-packages",
    "pods", "deriveddata", ".gradle", ".m2", "obj", "bin",
    "$recycle.bin", "system volume information",
    "codeyear-output", ".testrepo",
}

# Limit the size of each diff-tree response, never the history we examine.
MAX_COMMITS_PER_REPO = 1_000
_NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


@dataclass
class FileChange:
    path: str
    lang: str
    lines: int
    added: int = 0
    deleted: int = 0


@dataclass
class Commit:
    repo: str
    hash: str
    dt: datetime
    subject: str
    added: int
    deleted: int
    files: int
    author_email: str = ""
    author_name: str = ""
    changes: list[FileChange] = field(default_factory=list)


@dataclass
class RepoResult:
    path: Path
    name: str
    commits: list[Commit] = field(default_factory=list)
    warning: str | None = None
    remote: str | None = None
    readme_line: str | None = None
    root: str | None = None
    root_dt: datetime | None = None
    total_commits: int = 0
    tags_in_year: int = 0
    previous_tags_in_year: int = 0


def find_repos(root: Path, max_depth: int = 6) -> list[Path]:
    """Return git repositories under *root* (or *root* itself if it is one)."""
    root = root.resolve()
    if not root.exists():
        raise FileNotFoundError(f"路径不存在: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"不是文件夹: {root}")

    if (root / ".git").exists():
        return [root]

    repos: list[Path] = []
    base_parts = len(root.parts)

    def _on_error(_err: OSError) -> None:  # pragma: no cover - permission noise
        return None

    for current, dirs, _files in os.walk(root, onerror=_on_error):
        cur = Path(current)
        depth = len(cur.parts) - base_parts
        if depth > max_depth:
            dirs[:] = []
            continue

        dirs[:] = sorted(
            d for d in dirs
            if d.lower() not in SKIP_DIRS and not d.startswith(".")
        )

        if (cur / ".git").exists():
            repos.append(cur)
            # Do not descend into a repo: submodules would double count.
            dirs[:] = []

    return repos


def _repo_name(path: Path, root: Path) -> str:
    try:
        rel = path.relative_to(root)
    except ValueError:
        return path.name
    return rel.as_posix() if str(rel) != "." else path.name


def _parse_int(value: str) -> int:
    if value == "-" or not value:
        return 0
    try:
        return int(value)
    except ValueError:
        return 0


def _history_args(
    author: str | None, use_mailmap: bool, all_branches: bool
) -> list[str]:
    # Git's --since / --until prune by committer date. A rebase can put that
    # date in a different year, so only filter by the author's local %ad below.
    email, name = ("%aE", "%aN") if use_mailmap else ("%ae", "%an")
    args = [
        "log", "--no-merges", "--no-patch", "--no-notes", "--no-show-signature",
        "--no-color", "--no-decorate", "--encoding=UTF-8", "--date=format:%Y-%m-%dT%H:%M:%S",
        f"--format=%H%x00%ad%x00{email}%x00{name}%x00%s",
        "--use-mailmap" if use_mailmap else "--no-use-mailmap",
    ]
    if author:
        args.append(f"--author={author}")
    if all_branches:
        # --all would also include stash internals and remote-tracking refs.
        # Keep a detached HEAD too, and allow an unborn HEAD in an empty repo.
        args.extend(["--branches", "--tags", "--ignore-missing", "HEAD", "--"])
    return args


def _read_history(
    history: BinaryIO,
    result: RepoResult,
    start: str,
    end: str,
    identity: tuple[str, str] | None,
    aliases: list[str] | None,
    cancel_check: Callable[[], None] | None,
) -> list[Commit]:
    """Count lifetime commits and collect in-window commits in one pass."""
    selected = []
    for index, row in enumerate(history):
        if cancel_check and index % 1024 == 0:
            cancel_check()
        fields = row.decode("utf-8", errors="replace").rstrip("\r\n").split("\0", 4)
        if len(fields) != 5:
            continue
        sha, stamp, email, name, subject = fields
        mine = matches_identity(email, name, identity, aliases)
        if mine:
            result.total_commits += 1
        if not start <= stamp <= end:
            continue
        try:
            dt = datetime.fromisoformat(stamp)
        except ValueError:
            continue
        commit = Commit(
            repo=result.name, hash=sha, dt=dt, subject=subject.strip(),
            author_email=email.strip(), author_name=name.strip(),
            added=0, deleted=0, files=0,
        )
        # Keep filtered authors' headers for the report's "filtered" count.
        # Only commits that can enter the report need file-level diffs.
        result.commits.append(commit)
        if mine:
            selected.append(commit)
    return selected


def _load_changes(
    git: list[str], commits: list[Commit], deadline: float,
    cancel_check: Callable[[], None] | None,
) -> None:
    """Batch exact hashes via stdin to avoid Windows command-line limits."""
    command = [*git, "diff-tree", "--stdin", "--root", "-r", "--no-renames", "--numstat", "-z"]
    for start in range(0, len(commits), MAX_COMMITS_PER_REPO):
        if cancel_check:
            cancel_check()
        batch = {c.hash: c for c in commits[start:start + MAX_COMMITS_PER_REPO]}
        proc = subprocess.run(
            command,
            input=("\n".join(batch) + "\n").encode("ascii"),
            capture_output=True, creationflags=_NO_WINDOW,
            check=True, timeout=deadline - time.monotonic(),
        )
        if cancel_check:
            cancel_check()
        current = None
        for record in proc.stdout.decode("utf-8", errors="replace").split("\0"):
            if not record:
                continue
            if "\t" not in record:
                current = batch.get(record)
                continue
            if current is None:
                continue
            added_s, deleted_s, raw_path = record.split("\t", 2)
            added, deleted = _parse_int(added_s), _parse_int(deleted_s)
            current.files += 1
            current.added += added
            current.deleted += deleted
            path = normalize_path(raw_path)
            lang = language_for(path)
            if lang is not None:
                current.changes.append(
                    FileChange(path, lang, added + deleted, added, deleted)
                )


def _readme_line(repo_path: Path) -> str | None:
    """First meaningful line of the repo's README — the author's own words."""
    for name in ("README.md", "readme.md", "Readme.md", "README", "README.txt", "README.rst"):
        path = repo_path / name
        if not path.exists():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        fence = None
        for raw in text.splitlines():
            line = raw.strip()
            marker = re.match(r"^(`{3,}|~{3,})", line)
            if marker:
                token = marker.group(1)
                if fence is None:
                    fence = token
                elif token[0] == fence[0] and len(token) >= len(fence):
                    fence = None
                continue
            if fence or not line or line.startswith("<"):
                continue
            line = re.sub(r"^\s*(?:#{1,6}\s+|>\s*)+", "", line).strip()
            line = re.sub(r"\[!\[[^]]*\]\([^)]*\)\]\([^)]*\)", "", line)
            line = re.sub(r"!\[[^]]*\]\([^)]*\)", "", line)
            line = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", line)
            line = re.sub(r"\s+", " ", line).strip()
            if len(line) >= 6:
                return line[:110]
    return None


_ORIGIN_SECTION_RE = re.compile(
    r'^\[remote\s+"origin"\]\s*$([\s\S]*?)(?=^\[|\Z)', re.M
)
_ORIGIN_URL_RE = re.compile(r"^\s*url\s*=\s*(.+)$", re.M)


def _git_remote(repo_path: Path) -> str | None:
    git_cfg = repo_path / ".git" / "config"
    if git_cfg.is_file():
        try:
            cfg_text = git_cfg.read_text(encoding="utf-8", errors="replace")
            sec = _ORIGIN_SECTION_RE.search(cfg_text)
            if sec:
                m = _ORIGIN_URL_RE.search(sec.group(1))
                if m:
                    url = m.group(1).strip()
                    if url:
                        return url
            else:
                return None
        except OSError:
            pass
    try:
        proc = subprocess.run(
            ["git", "-c", f"safe.directory={repo_path.as_posix()}",
             "-C", str(repo_path), "remote", "get-url", "origin"],
            capture_output=True, creationflags=_NO_WINDOW,
            text=True, encoding="utf-8",
            errors="replace", timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    url = (proc.stdout or "").strip()
    return url or None


def _git_text(repo_path: Path, args: list[str], timeout: int = 30) -> str:
    """Run a small read-only git command; failures degrade to empty output."""
    try:
        proc = subprocess.run(
            ["git", "-c", f"safe.directory={repo_path.as_posix()}",
             "-C", str(repo_path), *args],
            capture_output=True, creationflags=_NO_WINDOW,
            text=True, encoding="utf-8",
            errors="replace", timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return (proc.stdout or "").strip() if proc.returncode == 0 else ""


def matches_identity(
    author_email: str,
    author_name: str,
    identity: tuple[str, str] | None,
    aliases: list[str] | None = None,
) -> bool:
    """True when a commit belongs to *identity* (or one of *aliases*)."""
    if identity is None:
        return True
    email, name = identity
    email_l = author_email.strip().lower()
    name_l = author_name.strip().lower()
    for value in [email, name, *(aliases or [])]:
        value = (value or "").strip().lower()
        if value and (email_l == value or name_l == value):
            return True
    return False


def _git_root_info(repo_path: Path) -> tuple[str | None, datetime | None]:
    """Fetch both root commit hash and its author date in one git call."""
    value = _git_text(
        repo_path,
        [
            "rev-list", "--max-parents=0",
            "--format=%ad", "--date=format:%Y-%m-%dT%H:%M:%S", "HEAD",
        ],
    )
    if not value:
        return None, None
    lines = [line.strip() for line in value.splitlines() if line.strip()]
    root_hash: str | None = None
    root_dt: datetime | None = None
    for idx, line in enumerate(lines):
        if line.startswith("commit "):
            candidate = line[7:].strip()
            if candidate:
                root_hash = candidate
                if idx + 1 < len(lines):
                    try:
                        root_dt = datetime.strptime(
                            lines[idx + 1], "%Y-%m-%dT%H:%M:%S"
                        )
                    except ValueError:
                        root_dt = None
                break
    return root_hash, root_dt


def _has_any_tags(repo_path: Path) -> bool:
    git_dir = repo_path / ".git"
    if not git_dir.is_dir():
        return True
    tags_dir = git_dir / "refs" / "tags"
    try:
        if tags_dir.is_dir() and any(tags_dir.iterdir()):
            return True
    except OSError:
        return True
    packed = git_dir / "packed-refs"
    if packed.is_file():
        try:
            return "refs/tags/" in packed.read_text(
                encoding="utf-8", errors="replace"
            )
        except OSError:
            return True
    return False


def _git_tags_in_year(
    repo_path: Path,
    year: int,
    *,
    since_dt: datetime | None = None,
    until_dt: datetime | None = None,
) -> int:
    if not _has_any_tags(repo_path):
        return 0
    value = _git_text(repo_path, ["for-each-ref", "--format=%(creatordate:short)", "refs/tags"])
    if since_dt is not None and until_dt is not None:
        start_s = since_dt.strftime("%Y-%m-%d")
        end_s = until_dt.strftime("%Y-%m-%d")
        return sum(
            1 for line in value.splitlines()
            if len(line.strip()) >= 10 and start_s <= line.strip()[:10] <= end_s
        )
    prefix = f"{year}-"
    return sum(1 for line in value.splitlines() if line.strip().startswith(prefix))


def scan_repo(
    repo_path: Path,
    root: Path,
    year: int,
    *,
    since_year: int | None = None,
    since_dt: datetime | None = None,
    until_dt: datetime | None = None,
    split_dt: datetime | None = None,
    author: str | None = None,
    timeout: int = 300,
    use_mailmap: bool = True,
    all_branches: bool = False,
    identity: tuple[str, str] | None = None,
    aliases: list[str] | None = None,
    cancel_check: Callable[[], None] | None = None,
) -> RepoResult:
    """Collect author-local dates, with optional previous-period comparison."""
    start_year = since_year if since_year is not None else year
    start = (since_dt.isoformat(timespec="seconds") if since_dt
             else f"{start_year:04d}-01-01T00:00:00")
    end = until_dt.isoformat(timespec="seconds") if until_dt else f"{year:04d}-12-31T23:59:59"
    name = _repo_name(repo_path, root)
    result = RepoResult(path=repo_path, name=name)
    git = ["git", "-C", str(repo_path)]
    args = _history_args(author, use_mailmap, all_branches)
    deadline = time.monotonic() + timeout
    if cancel_check:
        cancel_check()
    try:
        # Keep memory bounded for large repositories and retain subprocess.run's
        # timeout while Git walks the history. The temporary file closes before
        # any potentially large numstat output is requested.
        with tempfile.TemporaryFile() as history:
            for attempt in range(2):
                proc = subprocess.run(
                    [*git, *args], stdout=history, stderr=subprocess.PIPE,
                    creationflags=_NO_WINDOW, encoding="utf-8", errors="replace",
                    timeout=deadline - time.monotonic(),
                )
                if not proc.returncode:
                    break
                lower = proc.stderr.lower()
                if not attempt and ("dubious ownership" in lower or "safe.directory" in lower):
                    # Trust only the exact repository for these local commands.
                    git.extend(["-c", f"safe.directory={repo_path.resolve().as_posix()}"])
                    history.seek(0)
                    history.truncate()
                    continue
                if "not a git repository" in lower or "does not have any commits yet" in lower:
                    return result
                proc.check_returncode()
            history.seek(0)
            selected = _read_history(history, result, start, end, identity, aliases, cancel_check)
        if not selected:
            result.total_commits = 0
            return result
        _load_changes(git, selected, deadline, cancel_check)
    except subprocess.CalledProcessError as exc:
        stderr = exc.stderr or ""
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", errors="replace")
        lines = stderr.strip().splitlines()
        result.warning = lines[-1] if lines else f"git exited {exc.returncode}"
    except FileNotFoundError:
        result.warning = "找不到 git 命令"
    except subprocess.TimeoutExpired:
        result.warning = f"扫描超时（>{timeout}s）"
    except OSError as exc:
        result.warning = f"无法启动 git: {exc}"

    if result.warning:
        # Never mix incomplete batches with successfully scanned repositories.
        return RepoResult(path=repo_path, name=name, warning=result.warning)

    result.remote = _git_remote(repo_path)
    result.readme_line = _readme_line(repo_path)
    result.root, result.root_dt = _git_root_info(repo_path)
    result.tags_in_year = _git_tags_in_year(
        repo_path, year, since_dt=split_dt or since_dt, until_dt=until_dt
    )
    if split_dt is not None:
        result.previous_tags_in_year = _git_tags_in_year(
            repo_path, year - 1, since_dt=since_dt,
            until_dt=split_dt - timedelta(seconds=1),
        )
    elif since_year == year - 1:
        result.previous_tags_in_year = _git_tags_in_year(repo_path, year - 1)
    return result
