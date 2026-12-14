"""Exercise generation and the hand-off to the profile worker without a display."""

import queue
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from codeyear import github_public, i18n, profile, runner
from codeyear.scanner import RepoResult


@pytest.fixture
def app():
    pytest.importorskip("tkinter")
    from codeyear.gui import App

    app = App.__new__(App)
    app.cfg = {}
    app.cancel_event = threading.Event()
    app.queue = queue.Queue()
    app.start_btn, app.status, app.progress = Mock(), Mock(), Mock()
    app.root = Mock()
    app.busy = True
    return app


@pytest.mark.parametrize("stage", ["fetch", "render", "queued"])
def test_cancel_before_profile_update(app, tmp_path, monkeypatch, stage):
    from codeyear import gui

    def fetch(*args, **kwargs):
        if stage == "fetch":
            app._cancel()
        return SimpleNamespace(year=2026), [], "demo"

    def render(*args, **kwargs):
        if stage == "render":
            app._cancel()
        return [(key, tmp_path / key) for key in ("CARD", "CARD-DARK", "CARD-EN", "CARD-DARK-EN")]

    render_mock = Mock(side_effect=render)
    monkeypatch.setattr(github_public, "fetch_stats", fetch)
    monkeypatch.setattr(gui, "render", render_mock)
    worker = Mock()
    monkeypatch.setattr(gui.threading, "Thread", worker)
    app._work([], 6, 2026, tmp_path, None, 1, False, [], False, github_user="demo",
              profile_repo=str(tmp_path), push_profile=True)
    if stage == "queued":
        app._cancel()
    app._poll()
    worker.assert_not_called()
    assert render_mock.called == (stage != "fetch")
    app.status.configure.assert_called_with(text=i18n.tr("已取消扫描。"))
    assert not app.busy


def test_profile_transition_disables_cancel_before_push(app, tmp_path, monkeypatch):
    from codeyear import gui

    push = Mock(return_value=(tmp_path, True, True))
    monkeypatch.setattr(profile, "update_profile", push)
    thread = Mock()
    monkeypatch.setattr(gui.threading, "Thread", thread)
    written = [(key, tmp_path / key) for key in ("CARD", "CARD-DARK", "CARD-EN", "CARD-DARK-EN")]
    app._on_generated(SimpleNamespace(year=2026), written, [], tmp_path, "demo", True)
    app.start_btn.configure.assert_called_with(state="disabled")
    assert app.cancel_event is None
    call = thread.call_args.kwargs
    call["target"](*call["args"])
    suffix = "-EN" if i18n.get_lang() == "en" else ""
    push.assert_called_once_with("demo", 2026, tmp_path / ("CARD" + suffix),
                                 tmp_path / ("CARD-DARK" + suffix), push=True)
    assert app.queue.get_nowait()[0] == "done"


@pytest.mark.parametrize("jobs", [1, 2])
def test_cancel_during_final_repo(tmp_path, monkeypatch, jobs):
    cancel = threading.Event()

    def last_repo(*args, **kwargs):
        cancel.set()
        return RepoResult(tmp_path, "demo")

    monkeypatch.setattr(runner, "scan_repo", last_repo)
    with pytest.raises(RuntimeError, match=r"取消|Cancelled"):
        runner.scan([(tmp_path, tmp_path)], [tmp_path], 2026, None, jobs=jobs, cancel_event=cancel)


def test_cancel_between_output_formats(tmp_path, monkeypatch):
    cancel = threading.Event()

    def render_html(stats, path):
        cancel.set()
        return path

    en = Mock()
    monkeypatch.setattr(runner, "render_html", render_html)
    monkeypatch.setattr(runner, "render_html_en", en)
    with pytest.raises(RuntimeError, match=r"取消|Cancelled"):
        runner.render(SimpleNamespace(year=2026), tmp_path, {"html"}, cancel_event=cancel)
    en.assert_not_called()


def test_cancel_stops_subsequent_github_requests(monkeypatch):
    cancel = threading.Event()
    response = Mock(status=200, headers={})
    response.read.return_value = b'{"login": "demo"}'

    class Fetch:
        def __enter__(self):
            return response

        def __exit__(self, *args):
            cancel.set()

    urlopen = Mock(return_value=Fetch())
    monkeypatch.setattr(github_public.urllib.request, "urlopen", urlopen)
    with pytest.raises(RuntimeError, match=r"取消|Cancelled"):
        github_public.fetch_stats("demo", 2026, quiet=True, cancel_event=cancel)
    urlopen.assert_called_once()
