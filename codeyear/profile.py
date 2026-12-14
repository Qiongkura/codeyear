"""Optionally write the GitHub profile card into a local profile repo.

No network access happens unless ``push=True``. Even then, only the card
SVGs and the profile README are committed; the report and raw JSON stay
on this machine.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

_NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        creationflags=_NO_WINDOW,
    )


def _push_target(repo: Path) -> tuple[str, str, str]:
    """Verify the remote branch exactly matches HEAD before modifying anything."""
    branch = _git(repo, "symbolic-ref", "--quiet", "--short", "HEAD")
    if branch.returncode != 0 or not branch.stdout.strip():
        raise RuntimeError("Cannot push profile: HEAD must be on a branch with an upstream")
    name = branch.stdout.strip()
    remote = _git(repo, "config", "--get", f"branch.{name}.remote")
    merge = _git(repo, "config", "--get-all", f"branch.{name}.merge")
    remote_name = remote.stdout.strip()
    refs = merge.stdout.splitlines()
    if (remote.returncode != 0 or not remote_name or remote_name == "."
            or merge.returncode != 0 or len(refs) != 1
            or not refs[0].startswith("refs/heads/")):
        raise RuntimeError("Cannot push profile: configure a single remote upstream branch")
    head = _git(repo, "rev-parse", "--verify", "HEAD")
    if head.returncode != 0:
        raise RuntimeError("Cannot push profile: no existing HEAD commit")
    # Use this exact push URL and branch explicitly, regardless of push.default
    # or remote.pushDefault. Multiple push URLs cannot be checked atomically.
    urls = _git(repo, "remote", "get-url", "--push", "--all", remote_name)
    if urls.returncode != 0 or len(urls.stdout.splitlines()) != 1:
        raise RuntimeError("Cannot push profile: configure exactly one push URL")
    url = urls.stdout.strip()
    remote_ref = _git(repo, "ls-remote", "--exit-code", "--refs", url, refs[0])
    lines = remote_ref.stdout.splitlines()
    if remote_ref.returncode != 0 or len(lines) != 1:
        raise RuntimeError("Cannot push profile: cannot verify the remote upstream branch")
    fields = lines[0].split()
    if len(fields) != 2 or fields[1] != refs[0] or fields[0] != head.stdout.strip():
        raise RuntimeError("Cannot push profile: local HEAD differs from remote upstream; "
                           "resolve existing unpushed or incoming commits first")
    return url, refs[0], fields[0]


def _push(repo: Path, url: str, ref: str, old_head: str) -> None:
    """Push only our commit, if the verified remote ref has not changed."""
    commit = _git(repo, "rev-parse", "--verify", "HEAD")
    parents = _git(repo, "rev-list", "--parents", "-n", "1", "HEAD")
    parts = parents.stdout.split()
    if (commit.returncode != 0 or parents.returncode != 0 or len(parts) != 2
            or parts[0] != commit.stdout.strip() or parts[1] != old_head):
        raise RuntimeError("Cannot push profile: HEAD changed since verification")
    result = _git(repo, "push", url, f"{parts[0]}:{ref}")
    if result.returncode != 0:
        raise RuntimeError((result.stderr or "git push failed").strip())


def _latest_version(directory: Path, year: int) -> tuple[int, Path | None]:
    pattern = re.compile(rf"^codeyear-{year}-card-v(\d+)\.svg$")
    found: list[tuple[int, Path]] = []
    for path in directory.iterdir():
        match = pattern.match(path.name)
        if match:
            found.append((int(match.group(1)), path))
    if not found:
        return 0, None
    return max(found, key=lambda item: item[0])


# Match only local image references, never arbitrary SVG names in prose.
_CARD_REF = re.compile(
    r"""(?P<lead>(?<![\w-])(?:src|srcset)\s*=\s*["']|!\[[^\]\r\n]*\]\(\s*<?)"""
    r"""(?P<dir>(?:\./)?(?:(?!\.\./)[^/\\:"'<>?#\r\n()]+/)*)"""
    r"(?P<stem>codeyear-[0-9]{4}-card(?:-en)?(?:-v[0-9]+)?)"
    r"""(?P<dark>-dark)?\.svg(?=["')>?#\s])"""
)


def _rewrite_cards(
    text: str, prefix: str, year: int, light_name: str, dark_name: str,
) -> tuple[str, set[str]]:
    """Return the updated README and the previous card pairs it referenced."""
    old_names: set[str] = set()
    has_light = False

    def replace(match: re.Match) -> str:
        nonlocal has_light
        if match["dir"].removeprefix("./") != prefix.removeprefix("./"):
            return match[0]
        stem = match["stem"]
        old_names.update((f"{stem}.svg", f"{stem}-dark.svg"))
        if not match["dark"]:
            has_light = True
        name = dark_name if match["dark"] else light_name
        return match["lead"] + match["dir"] + name

    text = _CARD_REF.sub(replace, text)
    if old_names:
        text = re.sub(r'alt="CodeYear \d{4}"', f'alt="CodeYear {year}"', text)
    if not has_light:
        block = (
            '<p align="center">\n'
            "  <picture>\n"
            f'    <source media="(prefers-color-scheme: dark)" '
            f'srcset="{prefix}{dark_name}">\n'
            f'    <img src="{prefix}{light_name}" width="640" '
            f'alt="CodeYear {year}">\n'
            "  </picture>\n"
            "</p>\n"
        )
        text = text.rstrip() + "\n\n" + block
    return text, old_names - {light_name, dark_name}


def update_profile(
    repo_path: str | Path,
    year: int,
    light_card: str | Path,
    dark_card: str | Path,
    *,
    push: bool = False,
) -> tuple[Path, bool, bool]:
    """Update a local profile repo.

    Returns ``(repo, changed, pushed)``. Without ``push=True`` the working
    tree is updated but nothing is committed or sent anywhere.
    """

    repo = Path(repo_path).expanduser().resolve()
    if not (repo / ".git").exists():
        raise FileNotFoundError(f"不是 git 仓库: {repo}")

    if push:
        # A normal git commit includes the entire index, not just paths we add.
        # Refuse before modifying files so existing staged work cannot be pushed.
        staged = _git(repo, "diff", "--cached", "--quiet")
        if staged.returncode == 1:
            raise RuntimeError("Cannot push profile with existing staged changes")
        if staged.returncode != 0:
            raise RuntimeError((staged.stderr or "git diff failed").strip())
        dirty = _git(
            repo, "status", "--porcelain", "--untracked-files=all", "--",
            "README.md", ":(glob)**/codeyear-*.svg",
        )
        if dirty.returncode != 0:
            raise RuntimeError((dirty.stderr or "git status failed").strip())
        if dirty.stdout.strip():
            raise RuntimeError("Cannot push profile with existing README or card changes")
        push_target = _push_target(repo)

    light = Path(light_card)
    dark = Path(dark_card)
    if not light.exists() or not dark.exists():
        raise FileNotFoundError("找不到卡片文件，请先生成卡片")

    readme = repo / "README.md"
    text = readme.read_text(encoding="utf-8") if readme.exists() else ""
    ref = _CARD_REF.search(text)
    prefix = ref["dir"] if ref else "./"
    target = (repo / prefix).resolve()
    if not target.is_relative_to(repo):
        raise ValueError("Profile card directory is outside the repository")
    target.mkdir(parents=True, exist_ok=True)

    version, latest_light = _latest_version(target, year)
    latest_dark = target / f"codeyear-{year}-card-v{version}-dark.svg"
    reuse = (
        latest_light is not None and latest_light.is_file() and latest_dark.is_file()
        and latest_light.read_bytes() == light.read_bytes()
        and latest_dark.read_bytes() == dark.read_bytes()
    )
    changed: list[Path] = []
    if not reuse:
        version += 1
        # Do not overwrite an orphan dark card.
        while (target / f"codeyear-{year}-card-v{version}-dark.svg").exists():
            version += 1
    light_name = f"codeyear-{year}-card-v{version}.svg"
    dark_name = f"codeyear-{year}-card-v{version}-dark.svg"
    updated, obsolete = _rewrite_cards(text, prefix, year, light_name, dark_name)
    if not reuse:
        for source, name in ((light, light_name), (dark, dark_name)):
            shutil.copy2(source, target / name)
            changed.append(target / name)
    if updated != text:
        readme.write_text(updated, encoding="utf-8")
        changed.append(readme)
    # Only retire the pairs referenced by this README, after writing the new one.
    for name in sorted(obsolete):
        old = target / name
        if old.is_file() and old not in (light.resolve(), dark.resolve()):
            old.unlink()
            changed.append(old)
    if not changed:
        return repo, False, False

    pushed = False
    if push:
        paths = [f":(literal){path.relative_to(repo).as_posix()}" for path in changed]
        added = _git(repo, "add", "-A", "--", *paths)
        if added.returncode != 0:
            raise RuntimeError((added.stderr or "git add failed").strip())
        staged = _git(repo, "diff", "--cached", "--name-only")
        if staged.returncode != 0:
            raise RuntimeError((staged.stderr or "git diff failed").strip())
        if staged.stdout.strip():
            commit = _git(
                repo, "commit", "-m", f"Update CodeYear {year} card to v{version}",
                "--only", "--", *paths,
            )
            if commit.returncode != 0:
                raise RuntimeError((commit.stderr or "git commit failed").strip())
            _push(repo, *push_target)
            pushed = True
    return repo, True, pushed
