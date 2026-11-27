import subprocess
import threading
import time
from types import SimpleNamespace

import pytest

from plotlab import Dataset, RealtimePlot


@pytest.fixture
def pair():
    data = Dataset({"x": "X (V)", "y": "Y (A)"})
    plot = RealtimePlot(data, x="x", y="y")
    yield data, plot
    plot.close()


def test_light_import():
    subprocess.run(
        [
            "uv",
            "run",
            "python",
            "-c",
            "import sys; from plotlab import Dataset, RealtimePlot; assert 'plotly' not in sys.modules; assert 'marimo' not in sys.modules",
        ],
        check=True,
    )


def test_empty_first_sample_and_gaps(pair):
    data, plot = pair
    assert plot.status()["refresh_hz"] == 2
    assert plot.status()["max_points"] == 10000
    plot._repr_mimebundle_()
    assert not plot.figure.data
    data.append(x=None, y=1)
    plot.update()
    assert not plot.figure.data
    data.append(x=3, y=4)
    plot.update()
    assert tuple(plot.figure.data[0].x) == (None, 3)
    uid = plot.figure.data[0].uid
    plot.configure(max_points=1, title="custom", xlim=(0, 5))
    data.append(x=float("nan"), y=2)
    plot.update()
    assert plot.figure.data[0].visible is False
    data.append(x=1, y=2)
    plot.update()
    assert plot.figure.data[0].uid == uid
    assert plot.figure.data[0].visible
    assert plot.figure.layout.title.text == "custom"
    assert tuple(plot.figure.layout.xaxis.range) == (0, 5)
    plot.configure(ylim=(-3, 3), grid=False, line_color="red")
    plot.configure(xlim=None)
    assert plot.figure.layout.xaxis.autorange
    assert plot.figure.layout.yaxis.range == (-3, 3)
    assert not plot.figure.layout.xaxis.showgrid


def test_lifecycle_tail_and_csv(pair, tmp_path):
    data, plot = pair
    with data.record_csv(tmp_path / "all.csv", include_metadata=False):
        for i in range(10005):
            data.append(x=i, y=i * 2)
        plot.update()
        assert len(plot.figure.data[0].x) == 10000
        assert plot.figure.data[0].x[0] == 5
        plot.start()
        worker = plot._thread
        plot.start()
        assert plot._thread is worker
        data.append(x=10005, y=20010)
        plot.stop()
        assert plot.status()["last_sequence"] == len(data)
        assert not plot.status()["running"]
        plot.start()
        plot.stop()
    assert len((tmp_path / "all.csv").read_text().splitlines()) == len(data) + 1
    plot.close()
    plot.close()
    plot.stop()
    for action in (plot.start, plot.update, lambda: plot.configure(title="x")):
        with pytest.raises(RuntimeError, match="closed"):
            action()


def test_no_resend_and_worker_failure(pair, monkeypatch):
    data, plot = pair
    data.append(x=1, y=2)
    plot.update()

    def unexpected(*args):
        raise AssertionError("unchanged data was sent")

    monkeypatch.setattr(plot._backend, "update", unexpected)
    plot.update()
    monkeypatch.undo()
    data.append(x="bad", y=2)
    with pytest.warns(RuntimeWarning, match="stopped"):  # noqa: PT031 -- join before checking async warning
        plot.start()
        plot._thread.join(timeout=3)
    assert not plot.status()["running"]
    assert "TypeError" in plot.status()["last_error"]
    data.append(x=2, y=3)  # Acquisition remains usable.
    plot.configure(max_points=1)
    plot.start()
    plot.stop()
    assert plot.status()["last_error"] is None


@pytest.mark.parametrize(
    "options",
    [
        {"refresh_hz": 0},
        {"refresh_hz": float("inf")},
        {"max_points": True},
        {"max_points": 1.5},
        {"x": "absent"},
        {"backend": "other"},
    ],
)
def test_invalid_init(options):
    data = Dataset({"x": "X", "y": "Y"})
    with pytest.raises(ValueError):
        RealtimePlot(data, **({"x": "x", "y": "y"} | options))


def test_stop_timeout_prevents_replacement(pair):
    _, plot = pair

    class Stuck:
        def is_alive(self):
            return True

        def join(self, timeout):
            pass

    plot._thread = Stuck()
    try:
        with pytest.raises(TimeoutError):
            plot.stop()
        with pytest.raises(TimeoutError):
            plot.start()
        assert not plot.status()["closed"]
    finally:
        plot._thread = None


def test_cancellation_and_display_cache(pair, monkeypatch):
    data, plot = pair
    cancelled = threading.Event()

    class Cancellable(threading.Thread):
        @property
        def should_exit(self):
            return cancelled.is_set()

    monkeypatch.setattr("plotlab._display.thread_factory", lambda: Cancellable)
    data.append(x=1, y=2)
    first = plot._display_()
    assert plot._display_() is first
    model = plot._repr_mimebundle_()["application/vnd.jupyter.widget-view+json"][
        "model_id"
    ]
    assert (
        plot._repr_mimebundle_()["application/vnd.jupyter.widget-view+json"]["model_id"]
        == model
    )
    plot.start()
    cancelled.set()
    plot._thread.join(timeout=2)
    assert not plot.status()["running"]
    cancelled.clear()
    plot.start()
    plot.stop()


def test_default_render_rate_is_bounded(pair, monkeypatch):
    data, plot = pair
    calls = []
    render = plot._backend.update

    def record(*args):
        calls.append(time.monotonic())
        return render(*args)

    monkeypatch.setattr(plot._backend, "update", record)
    plot.start()
    end = time.monotonic() + 0.7
    i = 0
    while time.monotonic() < end:
        data.append(x=i, y=i)
        i += 1
        time.sleep(0.01)
    plot.close()  # close doesn't force an extra frame
    assert 1 <= len(calls) <= 2
    if len(calls) == 2:
        assert calls[1] - calls[0] >= 0.45


@pytest.mark.parametrize("marimo", [False, True])
def test_show_routes_to_cell_without_starting(pair, monkeypatch, marimo):
    data, plot = pair
    shown = []
    if marimo:
        fake = SimpleNamespace(output=SimpleNamespace(append=shown.append))
        monkeypatch.setattr("plotlab._display.marimo_runtime", lambda: fake)
        view = object()
        monkeypatch.setattr("plotlab._display.display_view", lambda figure: view)
    else:
        monkeypatch.setattr("plotlab._display.marimo_runtime", lambda: None)
        monkeypatch.setattr("IPython.display.display", shown.append)
    data.append(x=1, y=2)
    assert plot.show() is None
    assert plot.show() is None
    assert shown == [view, view] if marimo else shown == [plot, plot]
    assert not plot.status()["running"]
    plot.close()
    with pytest.raises(RuntimeError, match="closed"):
        plot.show()
    assert len(shown) == 2
