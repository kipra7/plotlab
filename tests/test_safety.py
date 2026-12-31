import csv
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

import plotlab
from plotlab import Dataset, LatestValue, RealtimePlot, csv_io


def test_protect_recording_across_datasets(tmp_path):
    path = tmp_path / "live.csv"
    a, b = Dataset({"x": "X"}), Dataset({"y": "Y"})
    with a.record_csv(path, include_metadata=False):
        a.append(x=1)
        alias = tmp_path / "alias.csv"
        alias.hardlink_to(path)
        for target in (path, alias):
            with pytest.raises(ValueError, match="already in use"):
                b.save_csv(target, overwrite=True)
        a.append(x=2)
    with path.open() as file:
        assert list(csv.reader(file)) == [["X"], ["1"], ["2"]]
    b.save_csv(path, overwrite=True)


def test_overwrite_error(tmp_path):
    path = tmp_path / "safe.csv"
    path.write_bytes(b"original")
    d = Dataset({"x": "X"})
    d.append(x="\ud800")
    with pytest.raises(UnicodeError):
        d.save_csv(path, overwrite=True)
    assert path.read_bytes() == b"original"
    assert list(tmp_path.iterdir()) == [path]
    Dataset({"x": "X"}).save_csv(path, overwrite=True)


def test_export_does_not_block_append(tmp_path, monkeypatch):
    d = Dataset({"x": "X"})
    for x in range(8200):
        d.append(x=x)
    original = csv_io._writer
    entered, release = Event(), Event()

    def slow(*args):
        entered.set()
        assert release.wait(5)
        return original(*args)

    monkeypatch.setattr(csv_io, "_writer", slow)
    path = tmp_path / "export.csv"
    with ThreadPoolExecutor(2) as pool:
        exporting = pool.submit(
            d.save_csv, path, include_metadata=False, overwrite=True
        )
        try:
            assert entered.wait(3)
            pool.submit(d.append, x=8200).result(timeout=2)
            with pytest.raises(ValueError, match="already in use"):
                d.save_csv(path, overwrite=True)
        finally:
            release.set()
        exporting.result()
    with path.open() as file:
        rows = list(csv.reader(file))
    assert len(rows) == 8201 and rows[-1] == ["8199"]
    assert len(d) == 8201


@pytest.fixture
def data():
    yield Dataset({"t": "Time", "a": "A", "b": "B"})
    plotlab.close_all()


def test_multiple_series(data):
    plot = RealtimePlot(
        data, x="t", y=["a", "b"], mode="lines+markers", marker_size=8, max_points=2
    )
    data.append(t=1, a=2, b=None)
    plot.update()
    first, second = plot.figure.data
    assert (first.name, second.name) == ("A", "B")
    assert first.mode == "lines+markers" and first.marker.size == 8
    assert second.visible is False
    data.append(t=2, a=None, b=3)
    data.append(t=3, a=4, b=5)
    plot.update()
    assert tuple(first.y) == (None, 4)
    assert tuple(second.y) == (3, 5)
    assert second.visible and tuple(second.customdata) == (2, 3)
    assert plot.status()["displayed_points"] == 2
    plot.configure(mode="markers", marker_size=9, line_color="red")
    for trace in plot.figure.data:
        assert trace.mode == "markers" and trace.marker.size == 9
        assert trace.line.color == "red"
    assert second.uid == plot.figure.data[1].uid
    second.visible = "legendonly"
    data.append(t=4, a=5, b=6)
    plot.update()
    assert second.visible == "legendonly"


@pytest.mark.parametrize(
    "bad", [{"mode": "dots"}, {"line_color": "bogus"}, {"marker_size": 0}]
)
def test_validate_before_first_point(data, bad):
    plot = RealtimePlot(data, x="t", y="a")
    with pytest.raises(ValueError):
        plot.configure(title="invalid", refresh_hz=7, **bad)
    assert plot.status()["refresh_hz"] == 2
    assert not plot.figure.layout.title.text
    data.append(t=1, a=2, b=3)
    plot.update()
    assert plot.figure.data[0].mode == "lines"
    with pytest.raises(ValueError):
        plot.configure(title="invalid", **bad)
    assert not plot.figure.layout.title.text


def test_notebook_rerun(data, tmp_path):
    with data.record_csv(tmp_path / "live.csv"):
        old = RealtimePlot(data, x="t", y="a", name="graph")
        old.start()
        value = LatestValue(data, column="b", name="readout")
        value.start()
        new = RealtimePlot(data, x="t", y="a", name="graph")
        assert old.status()["closed"] and not old.status()["running"]
        assert value.status()["running"]
        new.start()
        data.append(t=1, a=2, b=3)
        plotlab.stop_all()
        for view in (new, value):
            assert not view.status()["running"]
            assert view.status()["last_sequence"] == 1
            view.start()
        plotlab.close_all()
        assert new.status()["closed"] and value.status()["closed"]
        data.append(t=2, a=3, b=4)
    assert (tmp_path / "live.csv").read_text().endswith('"2","3","4"\n')


def test_stop_all_reports_failures(data):
    plot = RealtimePlot(data, x="t", y="a")
    value = LatestValue(data, column="b")
    value.start()
    data.append(t=1, a="bad", b=3)
    with pytest.raises(ExceptionGroup):
        plotlab.stop_all()
    assert not value.status()["running"]
    assert plot.status()["last_error"]
