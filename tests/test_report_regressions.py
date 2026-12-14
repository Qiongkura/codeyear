"""Regression checks for statistics shared by SVG, HTML and PNG reports."""

from datetime import datetime
from pathlib import Path

import pytest

from codeyear import card, html_report, runner
from codeyear.report_theme import decorate, to_english
from codeyear.scanner import Commit, FileChange, RepoResult
from codeyear.stats import build_stats, calendar_peak, compare_summary, peak_month


def _repo(name, *, added=1, deleted=0, changes=None):
    entry = Commit(name, name, datetime(2026, 5, 10), "Example commit",
                   added, deleted, 1, changes=changes or [])
    return RepoResult(Path(name), name, commits=[entry], total_commits=1)


def _rolling(year, *dates):
    repo = _repo("example")
    repo.commits = [
        Commit(repo.name, str(i), datetime.fromisoformat(day), "Example commit", 1, 0, 1)
        for i, day in enumerate(dates)
    ]
    return build_stats(
        year=year, root=".", repos=[repo], rolling=True,
        since_dt=datetime(year - 1, 11, 21), until_dt=datetime(year, 11, 20, 23, 59, 59),
    )


def test_zero_line_code_file_does_not_break_html_or_long_image(tmp_path):
    repo = _repo("demo", changes=[
        FileChange("__init__.py", "Python", 0), FileChange("README.md", "Markdown", 1),
    ])
    stats = build_stats(year=2026, root=".", repos=[repo])
    assert stats.file_count == 2
    assert stats.top_files == [] and stats.repo_details[0]["top_file"] is None
    assert "没有可统计的代码文件" in html_report.build_numbers(stats)
    # Renderers should tolerate old data too, even if it contains zeroes.
    stats.top_files = [("__init__.py", 0)]
    paths = dict(runner.render(stats, tmp_path, formats={"long", "html"}))
    assert set(paths) == {"LONG", "HTML", "HTML-EN"}
    assert all(path.stat().st_size > 0 for path in paths.values())


def test_rolling_peak_and_tooltips_use_actual_months():
    stats = _rolling(2026, "2025-11-25", "2025-11-26", "2025-12-01")
    previous = _rolling(2025, "2024-11-29", "2024-12-02", "2024-12-03")
    stats.previous = compare_summary(stats, previous)
    assert stats.monthly[0] == 3
    assert peak_month(stats) == (0, 11)
    assert calendar_peak(stats).count == 2
    svg = card.build_svg(stats, lang="en")
    assert "Peak Nov 2025 · 2" in svg and "67% of commits" in svg
    html = decorate(html_report.build_html(stats), stats)
    assert 'data-tip="2025-11–2025-12 · 3 次提交"' in html
    assert 'data-tip="2024-11–2024-12 · 3 次提交"' in html
    assert "本期峰值 2025-11 · 2 次" in html and "上期峰值 2024-12 · 2 次" in html
    en = to_english(html, stats)
    assert 'aria-label="2025-11–2025-12 · 3 commits"' in en
    assert "Current period peak 2025-11 · 2 commits" in en
    assert "Previous period peak 2024-12 · 2 commits" in en


def test_merged_bar_does_not_outrank_busier_single_month():
    stats = _rolling(2026, "2025-11-25", "2025-11-26", "2025-12-01", "2025-12-10",
                     "2026-11-02", "2026-11-03", "2026-11-04")
    assert stats.monthly[0] == 4 and stats.monthly[-1] == 3
    assert peak_month(stats) == (11, 11)
    assert "峰值 2026-11 · 3 次" in card.build_svg(stats)
    assert 'class="month-col peak" data-tip="2026-11 · 3 次提交"' in html_report.build_monthly(stats)


def test_repo_shares_and_table_use_filtered_line_changes():
    alpha = _repo("alpha", added=1002, changes=[FileChange("app.py", "Python", 2)])
    beta = _repo("beta", changes=[FileChange("app.py", "Python", 1)])
    stats = build_stats(year=2026, root=".", repos=[alpha, beta])
    assert stats.lines_changed == 1003
    html = decorate(html_report.build_html(stats), stats)
    assert "其余 1 个仓库 · 1</span>" in html and 'width:66.7%;' in html
    assert "<th>筛选后的变更行数</th>" in html
    en = to_english(html, stats)
    assert "<th>Filtered line changes</th>" in en
    assert "all additions and deletions" in en
    empty = build_stats(year=2026, root=".", repos=[_repo("a"), _repo("b")])
    assert "其余 1 个仓库 · 0</span>" in html_report.build_numbers(empty)


def test_published_reports_keep_navigation_separate_from_card_controls(tmp_path):
    stats = build_stats(year=2026, root=".", repos=[_repo("demo")])
    for _label, path in runner.render(stats, tmp_path, formats={"html"}):
        html = path.read_text(encoding="utf-8")
        assert html.count('class="to-top"') == 1
        assert html.index("<!--CARD_WIDGET_END-->") < html.index('class="to-top"')
        assert "const filters = $$('#index [data-filter]')" in html
        assert "document.querySelector('#index [data-filter].on')" in html
        assert 'data-card-theme="ocean"' in html and 'data-filter="all"' in html


@pytest.mark.parametrize(("added", "deleted", "zh", "en"), [
    (0, 3, "只删", "delete-only"),
    (3, 0, "只增", "add-only"),
    (0, 0, "没有行变更", "No lines changed"),
])
def test_add_delete_ratio_edge_cases(added, deleted, zh, en):
    repo = _repo("demo", added=added, deleted=deleted)
    stats = build_stats(year=2026, root=".", repos=[repo])
    assert zh in card.build_svg(stats)
    assert en in card.build_svg(stats, lang="en")
    if not added:
        panel = html_report.build_adddel(stats)
        assert "删除 / 新增 =" not in panel
        english = to_english(decorate(html_report.build_html(stats), stats), stats)
        assert ("Only deletions" if deleted else "No lines changed") in english


def test_incomplete_lifetime_total_shows_lower_bound():
    stats = build_stats(year=2026, root="https://github.com/jane", repos=[_repo("demo")])
    stats.total_commits_incomplete = True
    assert "≥1" in card.build_svg(stats) and "累计下限" in card.build_svg(stats)
    assert "lower bound" in card.build_svg(stats, lang="en")
    assert "只统计该账号名下" not in html_report.build_about(stats)
