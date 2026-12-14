# CodeYear · A Local-First Coding Yearbook

[![CI](https://github.com/Qiongkura/codeyear/actions/workflows/ci.yml/badge.svg)](https://github.com/Qiongkura/codeyear/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Qiongkura/codeyear)](https://github.com/Qiongkura/codeyear/releases/latest)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/)
[![Demo](https://img.shields.io/badge/demo-online-brightgreen)](https://qiongkura.github.io/codeyear/index.en.html)

**English** | [简体中文](README.md)

> Scan the git repositories on your own machine and turn them into a yearbook that belongs to you:
> a bilingual paper-archive HTML report, a 2400×3200 poster, a 2400×5330 long image, and a
> theme-aware GitHub profile card. Local-first by default — no sign-in, no upload. The public
> GitHub mode is an opt-in network feature.

![CodeYear report preview](docs/report-preview-en.png)

**Live demo**: [https://qiongkura.github.io/codeyear/index.en.html](https://qiongkura.github.io/codeyear/index.en.html)

**Sample reports**: [Chinese](docs/sample-report.html) · [English](docs/sample-report-en.html) — anonymized demo data; open either directly in a browser.

## Download / install

**Windows (no Python required)**: download `CodeYear.exe` from
[Releases](https://github.com/Qiongkura/codeyear/releases/latest), double-click it,
and choose your projects folder.

**Developers**:

```bash
pip install git+https://github.com/Qiongkura/codeyear.git
codeyear
```

Or install the wheel from the release:

```bash
pip install https://github.com/Qiongkura/codeyear/releases/download/v0.2.18/codeyear-0.2.18-py3-none-any.whl
```

> The exe is unsigned; Windows SmartScreen may warn. Click “More info → Run anyway”.
> On macOS / Linux use the wheel or run from source.

## 30-second quick start

Requires Python 3.9+ and Git. Replace `~/code` with the folder that contains your projects (not the CodeYear repo itself):

```bash
git clone https://github.com/Qiongkura/codeyear.git
cd codeyear
pip install -r requirements.txt
python -m codeyear scan ~/code --open
```

Or run it in one line without installing via uv (install [uv](https://docs.astral.sh/uv/) first):

```bash
uvx --from "https://github.com/Qiongkura/codeyear/releases/download/v0.2.18/codeyear-0.2.18-py3-none-any.whl" codeyear scan ~/code --open
# Or run straight from git:
uvx --from git+https://github.com/Qiongkura/codeyear.git codeyear scan ~/code --open
```

Useful scan flags and in-app updates:

```bash
# Count the past 365 days (rolling year) and exclude scratch/forked repos
codeyear scan ~/code --rolling --exclude "temp,*-demo" --open

# Check for or install the latest release (the GUI also notifies in-app)
codeyear update
```

On Windows use a path such as `C:\code`. The report goes to `codeyear-output/`; `--open` opens the HTML.

## Desktop GUI / terminal wizard

Prefer clicking? Run:

```bash
codeyear
```

This opens a desktop window: add multiple folders, check the repository count, watch progress, choose the output folder, and open the report when done.
On Windows you can also double-click `CodeYear.cmd` in the repo root.

Tkinter is required; it ships with Python on Windows/macOS. On Linux install `python3-tk`.
After installing the package, `codeyear-gui` works too.

## UI language

The CLI and terminal wizard follow the system locale by default, and can be forced to English:

```bash
codeyear --lang en scan ~/code --open
CODEYEAR_LANG=en codeyear scan ~/code --open
```

`--lang` goes before the subcommand. The GUI follows the same language setting; reports are always bilingual.
Launch the English GUI with `codeyear --lang en gui` (or `codeyear-gui --lang en`); its
"Open report" button opens the English HTML directly, while both HTML reports are always generated.
The English UI also generates the English PNG poster and long image. The "English / 中文"
button in the GUI header switches language in place and keeps your selected folders and settings.
`--profile-repo` uses the same language for the card written to your profile: Chinese by default, English with `--lang en`.

Prefer the terminal?

```bash
codeyear tui
```

The terminal wizard supports the same folders, repository count, progress bar, and output folder.

## Public GitHub mode (opt-in network)

If you do not want to scan local repositories first, try a public account:

```bash
codeyear github Qiongkura --year 2026 --out ./codeyear-github
```

- Reads public repositories only; private repositories are never touched.
- By default, CodeYear counts non-merge commits that GitHub attributes to this account in its own public repositories. Add `--include-contributed` to search public repositories owned by other people and organizations as well.
- Requires network access; fetches up to 200 commit details by default (`--max-commits`).
- Without a token it is capped at 30 commits and is easy to rate-limit; set `GITHUB_TOKEN` or pass `--token`.
- For accounts with many public commits, `GITHUB_TOKEN` in Actions is usually limited to
  1,000 requests/hour. Add a `CODEYEAR_TOKEN` (PAT) secret to the profile repo to avoid
  truncated statistics.
- Outputs the full report, poster, long image, cards, and `codeyear-2026-embed.md` for your profile README.
- Card only: add `--card-only` to skip the report, poster, and long image.
- Update the profile repo directly: add `--profile-repo ~/Qiongkura` (local only) or `--push-profile` (commit and push).
- Cross-year automation: add `--fallback-previous` to keep last year's card until the new year has commits.
- Faster repeated runs: add `--cache-dir ~/.cache/codeyear` to cache commit details by SHA.
- Card theme: `--theme paper|mono|forest|ocean`; [theme gallery](docs/themes.md).
- The local `scan` command remains the default; your code is not uploaded.

**Data limits in public mode**

- `--include-contributed` checks up to 1,000 search hits, including hits in your own repositories. CodeYear warns if the search fails or returns partial results.
- If GitHub cannot supply all-time counts, cards and posters show the known lower bound with `≥`. Data completeness warnings stop `--require-complete` and `--push-profile`.
- Each commit detail is one API request. `--max-commits` is a hard cap for that run (default 200; the profile Action template uses 5,000).
- The built-in `GITHUB_TOKEN` in Actions is usually limited to 1,000 requests/hour/repository; a `CODEYEAR_TOKEN` (PAT) usually gets 5,000/hour.
- Cached commit details are reused, so daily incremental updates are fast; the cache holds up to 5,000 details.
- Public-mode commit times are converted to the machine's local timezone, so late-night
  statistics depend on `TZ`. The profile template defaults to `TZ=Asia/Shanghai`; change it for your timezone.
  You can also pass `--tz UTC+8` / `CODEYEAR_TZ=Asia/Shanghai`; the public service accepts
  `/card.svg?...&tz=Asia/Shanghai`.
- For large histories or private repositories, use local `codeyear scan` to avoid API limits.

### Online card service

```bash
codeyear serve --port 8000
```

Open `http://127.0.0.1:8000`, enter a username, and get a card; the service uses a one-hour LRU cache and per-IP rate limiting.

Deploy to Render / Railway / Fly / a VPS: set `GITHUB_TOKEN` and run:

```bash
codeyear serve --host 0.0.0.0 --port $PORT --max-commits 500
```

The repo includes `Dockerfile` and `render.yaml`; Render can detect it directly. The image is also published to GHCR
(the package is private by default — set it to Public in GitHub Package settings for anonymous pulls):

```bash
docker run -p 8000:8000 -e GITHUB_TOKEN=your_token ghcr.io/qiongkura/codeyear:latest
```

```text
https://your-host/card.svg?username=Qiongkura&year=2026
https://your-host/card-dark.svg?username=Qiongkura&year=2026
https://your-host/card.svg?username=Qiongkura&year=2026&lang=en
```

`--max-commits` is the number of commit details fetched per request, not a GitHub total.
Each detail is one API call; the default is 200, and without a token it drops to 30.
Raise it with a token for fuller data; use local `scan` for complete history.

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/Qiongkura/codeyear)

If you only have Cloudflare, expose the local service with a tunnel:
[Cloudflare Tunnel setup](docs/cloudflare.md).

> Both the Action and the hosted service use public GitHub data only. To auto-update
> a local card that includes private repositories, use a local scheduled task or a
> self-hosted runner.
>
> The Action inserts the card block into the profile README automatically (including
> the first run) and uses versioned filenames to bypass GitHub's image cache. It runs
> daily at 04:00 UTC by default; change the workflow `cron` to weekly (`0 4 * * 1`)
> or monthly (`0 4 1 * *`). `--fallback-previous` keeps last year's card until the
> new year has commits. The template installs the latest release wheel by default.
> To pin a release, change `CODEYEAR_VERSION` from `latest` to `0.2.18`. For high-volume accounts,
> add a `CODEYEAR_TOKEN` (PAT) secret to the profile repo; the template prefers it
> and falls back to `GITHUB_TOKEN`, which is usually limited to 1,000 requests/hour.

GitHub Action template: [docs/codeyear-card.yml](docs/codeyear-card.yml).

Usage:

1. Create `.github/workflows/codeyear-card.yml` in `<username>/<username>`
2. Paste the template
3. Run `Update CodeYear card` once from the Actions tab

After that it updates on the cron schedule. The card block is inserted automatically
and old-year references are replaced.

## What it is

CodeYear is a year-in-review for developers. Official Wrapped-style reports usually cover only public data and require authorization, while most of our code lives in private repositories, company intranets, or Gitee. CodeYear reads `.git` on your machine, so private projects, offline environments, and work laptops all work.

By default it counts only commits authored by you (matching git `user.name` / `user.email`) and merges copies of the same project (`work/`, `backup/`, forks) so nothing is double-counted.

## What's in the report

**Year at a glance**
- One data-driven title (works late at night, mostly fixing bugs, deletes more than writes, …)
- Four metric badges (commits / languages / repositories / active days) plus a numeric summary

**Yearly records**
- Busiest day/week, longest streak, longest gap, largest single commit, longest commit message
- Time and repository of the first and last commit

**Repository profiles** (top 3 by commits)
- Commits, line changes, main languages, first → latest commit
- Most-edited file, three recent real commits
- Description taken from the first line of the repository README

**Full repository index**
- One-line README summary, stack, filtered lines changed, latest commit, activity status
- Filter by main language and search by keyword; repositories without a README are marked honestly

**Data analysis**
- Monthly rhythm, 7×24 commit clock, full-year heatmap
- Code composition by lines, language breakdown, **quarterly language shifts**
- Commit-size distribution, commit types, keywords, **message-length distribution**
- Add/delete ratio (including the repo with the most deletions), **coding sessions** (commits within 2 hours count as one)
- Repository lifecycle Gantt chart, **repo graveyard** (untouched for 30 days)
- Most-edited files (full paths)
- Local history includes all-time commits, the earliest root commit, new repositories and version tags.
- Year-over-year: `--compare` scans the previous year; the cover shows a summary, and the data section has a 10-metric table plus a 12-month grouped bar chart

**Design**
- Paper archive: warm paper, ink, vermilion accent, large serif headings + monospaced data, square corners, hairlines
- Layout: a book-spine contents rail, an oversized year cover (showing the scanned folders),
  a light four-cell stats table, a "Next" link at the end of every section, scroll-spy navigation,
  and a back-to-top button
- Motion: a quiet page fade plus short hover/active transitions; no scroll bouncing or count-up numbers; respects `prefers-reduced-motion`
- Bilingual: generates both Chinese and English reports from the same data, switchable in-page
- Vanilla JS only; respects `prefers-reduced-motion`
- System fonts only (Georgia / Songti / SimSun + Consolas); no external font requests
- GitHub card: 640×1254 poster layout, transparent background, Chinese and English versions, each in light/dark, hierarchy from type, hairlines, and one terracotta accent
- Eight plain-language insights: main project, coding hours, commit size, session length, add/delete ratio, busiest month, focus spread, commit-message style
- Card themes: paper / mono / forest / ocean; the public card service accepts a `theme` parameter
- The report can be printed or saved as PDF directly from the browser
- Accessibility: skip link, keyboard focus styles, chart aria-labels

## Install and outputs

The command above installs Pillow and packaging. To install CodeYear as a global command:

```bash
pip install -e .
codeyear scan ~/code --year 2026 --open
```

Outputs go to `./codeyear-output/` by default:

```text
codeyear-2026.html          Chinese report; open in a browser
codeyear-2026-en.html       English report, same data
codeyear-2026.png           2400×3200 poster (2× render)
codeyear-2026-en.png        English poster (generated when the UI is English)
codeyear-2026-long.png      2400×5330 full-length image
codeyear-2026-en-long.png   English full-length image (English UI only)
codeyear-2026-card.svg      640×1254 GitHub profile card (transparent, light)
codeyear-2026-card-dark.svg 640×1254 dark variant (transparent)
codeyear-2026-card-en.svg   640×1254 English profile card (transparent, light)
codeyear-2026-card-en-dark.svg 640×1254 English card, dark variant
codeyear-2026.json          raw statistics for further processing
```

Poster sample (same data):

<img src="docs/sample-en.png" width="420" alt="CodeYear English poster sample">

Full-length sample: [docs/sample-en-long.png](docs/sample-en-long.png)

## Put it on your GitHub profile

The scan also produces Chinese and English cards, each in light and dark, all with transparent backgrounds. Commit the pair for your language to your profile repository (the repository named after your username, e.g. `Qiongkura/Qiongkura`) and use `<picture>` in its README to switch by theme (the English pair is shown here; use `codeyear-2026-card.svg` / `codeyear-2026-card-dark.svg` for Chinese):

```md
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./codeyear-2026-card-en-dark.svg">
  <img src="./codeyear-2026-card-en.svg" width="640" alt="CodeYear 2026">
</picture>
```

With `<picture>`, GitHub picks the right version for the viewer's theme. If you only use `<img>`, dark mode will show the light card. The card is a static file: re-run the scan and commit to update it.

> GitHub caches README images through its image proxy, so an updated SVG with the same name may still show the old version. When you use `--profile-repo` or the Action below, CodeYear writes versioned filenames and rewrites the README automatically; manual updates still need a rename or query string.

### Update the profile repo automatically

If you have a local clone of your profile repo:

```bash
# Local only — no network
codeyear scan ~/code --year 2026 --profile-repo ~/Qiongkura

# Alternatively, commit and push from a clean profile repository (network)
codeyear scan ~/code --year 2026 --profile-repo ~/Qiongkura --push-profile

# Cross-year task: keep last year's card until the new year has commits
codeyear scan ~/code --year 2026 --profile-repo ~/Qiongkura --push-profile --fallback-previous
```

`--profile-repo` must be a local clone. Without `--push-profile`, only local files change.
With it, only the card SVGs and profile README are committed; the report and JSON stay local.
CodeYear keeps the local directory from an HTML or Markdown image reference. When card content changes, it writes `codeyear-2026-card-vN.svg` and removes the pair it replaced. It also repairs missing README references when the card content is unchanged.
In the GUI, cancellation takes effect after the current step finishes. Files already written remain in the output directory. Cancel is disabled once the profile update starts.

For private repositories, schedule it with Task Scheduler, cron, or a self-hosted runner:
[scheduled private cards](docs/schedule.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/sample-card-en-dark.svg">
  <img src="docs/sample-card-en.svg" width="640" alt="CodeYear GitHub profile card sample">
</picture>

## Only your own commits

- Reads your global `git config user.name` / `user.email` and keeps only commits authored by you.
- To count everyone: add `--all-authors`.
- To pick an author explicitly: add `--author "you@example.com"`.
- Copies of the same project (same `remote` or same first commit) keep only the copy with the most commits.
- All-time totals apply the selected author and branch filters to deduplicated repositories with matching commits in the report period. The earliest commit date comes from their root commits.
- Commits made with another email/name may be filtered out; use `--author` or `--all-authors` to override.
- Keep old identities: `--alias "old@example.com"` (repeatable); those commits still count as yours.
- Repositories with a `.mailmap` are mapped automatically; use `--no-mailmap` to ignore it.
- By default only the current branch is scanned; `--all-branches` includes every local branch/tag (merge commits are still excluded).
  The GUI has the same field under “旧邮箱/名字”, comma-separated.

## Common options

| Option | Description |
| --- | --- |
| `--year 2026` | Year to report; defaults to the current year |
| `--out ./out` | Output directory |
| `--author "you@example.com"` | Only count the matching git author |
| `--all-authors` | Count every author (default: only you) |
| `--compare` | Also scan last year and show deltas (roughly doubles scan time) |
| `--fallback-previous` | Keep last year's report/card when the requested year has no commits |
| `--alias "old@example.com"` | Extra author email/name, repeatable |
| `--no-mailmap` | Ignore a repository's `.mailmap` (used automatically by default) |
| `--all-branches` | Include every local branch/tag (default: current branch only) |
| `--max-depth 6` | Maximum folder depth per root to search for repositories |
| `--timeout 300` | Per-repository timeout in seconds |
| `--jobs N` | Repositories scanned in parallel; defaults to your CPU cores (2–8) |
| `--no-png` / `--no-html` | Skip one of the outputs |
| `--no-long` | Skip the full-length image (generated by default) |
| `--no-card` | Skip the GitHub profile card |
| `--profile-repo PATH` | Write the card and README into a local profile repo (no network) |
| `--push-profile` | Commit and push the profile repo after updating (network) |
| `--open` | Open the report when done |
| `--quiet` | Suppress scan progress |

Examples:

```bash
# One repository only
codeyear scan . --year 2026

# Multiple repositories with an explicit author
codeyear scan D:\code --year 2026 --author "you@example.com"

# Include teammates' commits
codeyear scan D:\code --year 2026 --all-authors

# Multiple roots
codeyear scan D:\work E:\oss --year 2026

# Compare with last year
codeyear scan D:\code --year 2026 --compare
```

## Config file (optional)

Put common defaults in `~/.codeyear.json` (or point `CODEYEAR_CONFIG` at a file):

```json
{
  "roots": ["D:/code"],
  "year": 2026,
  "aliases": ["old@example.com"],
  "compare": true,
  "all_branches": true,
  "jobs": 4,
  "out": "codeyear-output"
}
```

Supported keys: `roots / year / out / author / all_authors / aliases / compare /
fallback_previous / all_branches / no_mailmap / jobs / max_depth / timeout /
theme / max_commits / open`. Explicit CLI flags win; missing files and invalid
field types are ignored. For config-backed booleans, use the opposite flag to
override a saved value for one invocation. On `scan`, the pairs are
`--rolling` / `--no-rolling`, `--compare` / `--no-compare`,
`--fallback-previous` / `--no-fallback-previous`, `--all-branches` /
`--no-all-branches`, `--all-authors` / `--no-all-authors`, `--no-mailmap` /
`--mailmap`, and `--open` / `--no-open`. On `github`, `--open` /
`--no-open` overrides `open`. If both forms are supplied, the last one wins.
For example, `codeyear scan . --mailmap --no-compare` enables mailmap and
turns off comparison even if the configuration says otherwise.

## Privacy

- CLI `scan` runs locally without network requests unless `--push-profile` is enabled.
- The GUI checks for updates online at startup; set `CODEYEAR_NO_UPDATE_CHECK=1` to disable the automatic check.
- `github`, `serve`, and `--push-profile` are optional network features. Pushing sends the card and profile README, including the data they contain.
- Before pushing, the local HEAD must match the remote upstream, the index must be clean, and the README and card files must have no uncommitted changes. Public-data warnings cancel `--push-profile`; `github --require-complete` also fails on warnings for separate automation.
- Local scans read commit metadata with `git log` and file names and line counts with `git diff-tree --numstat`. CodeYear stores metadata in a local temporary file and deletes it after reading. Reports also use tags, remote URLs, README summaries and Git author mappings.
- Output files are ignored by `.gitignore` by default.
- Local reports say `LOCAL ONLY · no data uploaded` in the footer; public-mode reports label their public data source.
- On git's `dubious ownership` error (common with copied repositories), it retries with `safe.directory` for that repository only; your global git config is never changed.

## Known limitations

- Merge commits are excluded (`--no-merges`).
- Local scans use the Git author date (`%ad`) in the author's recorded time zone.
- Binaries, images, lockfiles, and build artifacts are excluded from language/file statistics.
- A commit that appears in multiple repositories is counted once.
- Filtered lines changed count additions and deletions in recognized files after exclusions. Editing the same line repeatedly counts each change.

## How it works

1. Read commit metadata for the selected branches, filter by author date and identity, and fetch file changes in batches.
2. Deduplicate by commit hash and merge copies by project lineage.
3. Aggregate by day, hour, weekday, quarter, language, and file.
4. Render the paper report, poster, long image, and profile card.

Languages are mapped from file extensions. Lockfiles, build artifacts, images, and binaries are filtered out so `package-lock.json` does not win "most-edited file".

## Roadmap

- [x] Paper-archive HTML report with motion
- [x] Only your commits (`--all-authors` to opt out)
- [x] Merge project copies by lineage
- [x] Yearly records / 7×24 clock / coding sessions / quarterly languages / repo graveyard
- [x] Paper-themed PNG poster
- [x] Theme-aware GitHub profile card (light/dark, transparent)
- [x] Year-over-year comparison (cover summary + data panel)
- [x] File-level refactoring leaderboard (most-deleted files)
- [x] PyInstaller exe / desktop shell
- [x] English README
- [x] English HTML report
- [x] Optional profile sync (local or push)
- [x] Daily GitHub profile card update (Action)
- [x] Interactive wizard (multiple folders, repo count, progress, output location)
- [x] Desktop GUI (Tkinter, double-clickable)
- [x] Public GitHub mode (username in, report out)
- [x] Public card service (Render / Docker / Cloudflare Tunnel)
- [x] Card themes (paper / mono / forest / ocean) with in-report live preview & SVG download
- [x] Rolling 365-day window (`--rolling`) and repository exclusion (`--exclude`)
- [x] In-app update check and one-click upgrade (`codeyear update` / GUI)
- [x] Repository search and print styles
- [x] Multi-root CLI
- [x] pytest suite + GitHub Actions CI
- [x] Parallel scanning (`--jobs`)
- [x] Old identity aliases (`--alias`)

## Development

```bash
# Generate a report locally
python -m codeyear scan I:\projects --year 2026 --out ./out

# Syntax check
python -m compileall -q codeyear

# Lint
ruff check codeyear tests tools

# Tests + coverage (CI gate 75%; UI/poster modules are excluded)
pip install -e ".[dev]"
pytest -q --cov=codeyear --cov-report=term-missing
```

Code layout:

```text
codeyear/
  scanner.py      find repositories + parse git log + README first line
  stats.py        aggregation / identity filtering / copy merging / metrics
  keywords.py     commit keyword extraction
  languages.py    extension → language mapping and filters
  html_report.py  paper-archive HTML report (inline CSS/JS)
  report_theme.py new report theme / English edition
  card.py         GitHub profile card
  poster.py       PNG poster (Pillow)
  personas.py     coding persona
  github_public.py public GitHub data mode
  runner.py       shared scan + render pipeline (GUI/wizard)
  gui.py          Tkinter desktop GUI
  wizard.py       terminal wizard
  server.py       public card HTTP service
  profile.py      local / pushed profile card sync
  cli.py          command line
```

## License

MIT
