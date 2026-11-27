import subprocess
import threading
import time
from types import SimpleNamespace

import pytest

from plotlab import Dataset, LatestValue


@pytest.fixture
def pair():
    data = Dataset({"voltage": "Voltage (V)", "current": "Current (A)"})
    value = LatestValue(data, column="voltage", format=".4f")
    yield data, value
    value.close()


def test_light_import_and_no_plotting_engine():
    code = """
import sys
class NoPlotting:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in ('plotly', 'marimo'):
            raise ImportError('plotting/runtime dependency is unavailable')
sys.meta_path.insert(0, NoPlotting())
from plotlab import Dataset, LatestValue
assert 'anywidget' not in sys.modules
assert 'traitlets' not in sys.modules
data = Dataset({'v': 'Voltage (V)'})
value = LatestValue(data, column='v')
data.append(v=0.123456789)
value.update()
assert value.widget.text == '0.123457'
assert not value.status()['running']
value.close()
"""
    subprocess.run(["uv", "run", "python", "-c", code], check=True)


def test_missing_widget_dependencies():
    code = """
import sys
class NoWidgets:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in ('anywidget', 'traitlets'):
            raise ImportError('widget dependency is unavailable')
sys.meta_path.insert(0, NoWidgets())
from plotlab import Dataset, LatestValue
try:
    LatestValue(Dataset({'v': 'V'}), column='v')
except ImportError as error:
    assert 'plotlab[widgets]' in str(error)
else:
    raise AssertionError('expected missing dependency error')
"""
    subprocess.run(["uv", "run", "python", "-c", code], check=True)


def test_latest_row_format_missing_and_no_resend(pair, monkeypatch):
    data, value = pair
    widget = value.widget
    assert widget.label == "Voltage (V)"
    assert widget.text == "—"
    assert value.status()["refresh_hz"] == 2
    changes = []
    widget.observe(lambda change: changes.append(change["new"]), names="text")
    snapshots = []
    original = data.snapshot

    def snapshot(**kwargs):
        snapshots.append(kwargs)
        return original(**kwargs)

    monkeypatch.setattr(data, "snapshot", snapshot)
    for number in range(1000):
        data.append(voltage=number, current=0)
    value.update()
    assert widget.text == "999.0000"
    assert snapshots == [{"limit": 1}]
    value.update()
    assert snapshots == [{"limit": 1}]
    data.append(voltage=999.000001, current=1)
    value.update()
    assert changes == ["999.0000"]
    assert value.status()["last_sequence"] == 1001
    for missing in (None, float("nan"), float("inf"), -float("inf")):
        data.append(voltage=missing, current=2)
        value.update()
        assert widget.text == "—"
    assert changes == ["999.0000", "—"]
    assert len(data) == 1005


def test_existing_data_display_cache_and_integer_formats():
    data = Dataset({"v": "<b>Voltage</b> (V)"})
    data.append(v=42)
    value = LatestValue(data, column="v", format="04d")
    try:
        first = value._display_()
        assert value._display_() is first
        assert value.widget.text == "0042"
        model = value._repr_mimebundle_()[0]["application/vnd.jupyter.widget-view+json"]
        assert (
            value._repr_mimebundle_()[0]["application/vnd.jupyter.widget-view+json"]
            == model
        )
        assert not value.status()["running"]
    finally:
        value.close()


def test_lifecycle_independent_widgets_and_csv(pair, tmp_path):
    data, voltage = pair
    current = LatestValue(data, column="current", refresh_hz=20)
    widget = voltage.widget
    try:
        with data.record_csv(tmp_path / "all.csv", include_metadata=False):
            voltage.start()
            worker = voltage._thread
            voltage.start()
            assert voltage._thread is worker
            current.start()
            data.append(voltage=1, current=2)
            assert voltage.stop() is None
            assert widget.text == "1.0000"
            data.append(voltage=3, current=4)
            current.stop()
            assert widget.text == "1.0000"
            assert current.widget.text == "4"
            voltage.start()
            voltage.stop()
            assert widget.text == "3.0000"
        assert len((tmp_path / "all.csv").read_text().splitlines()) == 3
        voltage.close()
        voltage.close()
        voltage.stop()
        assert voltage.status()["closed"]
        for action in (
            voltage.start,
            voltage.update,
            voltage.show,
            lambda: voltage.widget,
        ):
            with pytest.raises(RuntimeError, match="closed"):
                action()
    finally:
        current.close()


@pytest.mark.parametrize("bad", ["not numeric", True])
def test_errors_stop_only_display_and_can_recover(pair, bad):
    data, value = pair
    widget = value.widget
    data.append(voltage=1, current=2)
    value.update()
    data.append(voltage=bad, current=2)
    with pytest.raises(TypeError, match="numeric"):
        value.update()
    assert widget.text == "—"
    with pytest.warns(RuntimeWarning, match="LatestValue stopped"):  # noqa: PT031 -- join before checking async warning
        value.start()
        value._thread.join(timeout=2)
    assert not value.status()["running"]
    assert "TypeError" in value.status()["last_error"]
    data.append(voltage=5, current=6)
    value.start()
    value.stop()
    assert widget.text == "5.0000"
    assert value.status()["last_error"] is None


@pytest.mark.parametrize("refresh_hz", [0, -1, True, float("nan"), float("inf"), "2"])
def test_invalid_frequency(refresh_hz):
    with pytest.raises(ValueError):
        LatestValue(Dataset({"v": "V"}), column="v", refresh_hz=refresh_hz)


def test_invalid_constructor():
    with pytest.raises(TypeError, match="Dataset"):
        LatestValue([], column="v")
    data = Dataset({"v": "V"})
    with pytest.raises(ValueError, match="column"):
        LatestValue(data, column="missing")
    with pytest.raises(ValueError):
        LatestValue(data, column="v", format="{:.4f}")
    with pytest.raises(TypeError, match="format"):
        LatestValue(data, column="v", format=4)


def test_cancellation_and_timeout(pair, monkeypatch):
    _, value = pair
    cancelled = threading.Event()

    class Cancellable(threading.Thread):
        @property
        def should_exit(self):
            return cancelled.is_set()

    monkeypatch.setattr("plotlab._display.thread_factory", lambda: Cancellable)
    value.start()
    cancelled.set()
    value._thread.join(timeout=2)
    assert not value.status()["running"]
    cancelled.clear()
    value.start()
    value.stop()

    class Stuck:
        def is_alive(self):
            return True

        def join(self, timeout):
            pass

    value._thread = Stuck()
    try:
        with pytest.raises(TimeoutError):
            value.stop()
        with pytest.raises(TimeoutError):
            value.start()
        with pytest.raises(TimeoutError):
            value.close()
        assert not value.status()["closed"]
    finally:
        value._thread = None


def test_poll_rate_is_bounded(pair, monkeypatch):
    data, value = pair
    calls = []
    original = data.snapshot

    def snapshot(**kwargs):
        calls.append(time.monotonic())
        return original(**kwargs)

    monkeypatch.setattr(data, "snapshot", snapshot)
    data.append(voltage=1, current=1)
    value.start()
    deadline = time.monotonic() + 0.7
    while time.monotonic() < deadline:
        data.append(voltage=1, current=1)
        time.sleep(0.01)
    value.close()
    assert 1 <= len(calls) <= 2
    if len(calls) == 2:
        assert calls[1] - calls[0] >= 0.45


@pytest.mark.parametrize("marimo", [False, True])
def test_show_without_starting(pair, monkeypatch, marimo):
    data, value = pair
    shown = []
    view = object()
    if marimo:
        fake = SimpleNamespace(output=SimpleNamespace(append=shown.append))
        monkeypatch.setattr("plotlab._display.marimo_runtime", lambda: fake)
        monkeypatch.setattr("plotlab._display.display_view", lambda widget: view)
    else:
        monkeypatch.setattr("plotlab._display.marimo_runtime", lambda: None)
        monkeypatch.setattr("IPython.display.display", shown.append)
    data.append(voltage=0.1, current=1)
    assert value.show() is None
    assert value.show() is None
    assert shown == ([view, view] if marimo else [value, value])
    assert not value.status()["running"]
