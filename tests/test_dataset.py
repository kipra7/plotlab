import csv
import io
import json
import os
import subprocess
import threading
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from plotlab import Dataset, timestamped_path


def read_file(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines(keepends=True)
    meta = {}
    while lines and lines[0].startswith("# "):
        key, value = lines.pop(0)[2:].split(": ", 1)
        meta[key] = json.loads(value)
    return meta, list(csv.reader(io.StringIO("".join(lines))))


def test_columns_validation_and_snapshot():
    metadata = {"nested": {"sample": "A"}}
    data = Dataset({"v": "Voltage (V)", "i": "Current (A)"}, metadata)
    metadata["nested"]["sample"] = "B"
    assert data.metadata["nested"]["sample"] == "A"
    assert data.columns() == ("v", "i")
    assert data.columns(labels=True) == ("Voltage (V)", "Current (A)")
    for bad in ({"v": 1}, {"v": 1, "i": 2, "extra": 3}):
        with pytest.raises(ValueError):
            data.append(**bad)
    with pytest.raises(TypeError):
        data.append(v=[], i=2)
    assert len(data) == 0
    for index in range(10):
        data.append(i=index * 2, v=index)
    snapshot = data.snapshot(after=3, limit=2)
    assert snapshot.rows == ((8, 16), (9, 18))
    assert snapshot.sequences == (9, 10)
    assert data.snapshot(after=100).rows == ()
    with pytest.raises(FrozenInstanceError):
        snapshot.rows = ()
    for after, limit in ((-1, None), (True, None), (0, 0), (0, 1.5)):
        with pytest.raises(ValueError):
            data.snapshot(after=after, limit=limit)


@pytest.mark.parametrize(
    "columns", [{}, {"bad key": "V"}, {"v": ""}, {"v": "same", "i": "same"}]
)
def test_bad_columns(columns):
    with pytest.raises(ValueError):
        Dataset(columns)


def test_export_and_metadata(tmp_path):
    data = Dataset({"v": "電圧 (V)", "note": "Note"}, {"comment": "日本語\n#備考"})
    data.append(v=1.25, note='#line\n"quoted",text')
    path = data.save_csv(tmp_path / "T_300K.csv", timestamp=True)
    assert path.stem.startswith("T_300K_")
    meta, rows = read_file(path)
    assert meta["metadata"] == data.metadata
    assert "+" in meta["file_created_at"] or "-" in meta["file_created_at"][-6:]
    assert rows == [["電圧 (V)", "Note"], ["1.25", '#line\n"quoted",text']]
    with pytest.raises(FileExistsError):
        data.save_csv(path)
    data.save_csv(path, include_metadata=False, overwrite=True)
    assert read_file(path)[0] == {}
    candidate = timestamped_path(tmp_path / "test.csv")
    assert candidate.parent == tmp_path and not candidate.exists()
    data.metadata["bad"] = object()
    with pytest.raises(TypeError):
        data.save_csv(tmp_path / "invalid.csv")
    assert not (tmp_path / "invalid.csv").exists()


@pytest.mark.parametrize("error", [RuntimeError("cancel"), KeyboardInterrupt()])
def test_interruption_flushes_all_rows(tmp_path, error):
    data = Dataset({"x": "X"}, {"temperature_K": 300})
    data.append(x=0)
    path = tmp_path / "interrupted.csv"
    with pytest.raises(type(error)), data.record_csv(path, flush_interval=3600):
        data.append(x=1)
        data.metadata["temperature_K"] = 400
        raise error
    meta, rows = read_file(path)
    assert meta["metadata"]["temperature_K"] == 300
    assert rows == [["X"], ["0"], ["1"]]
    data.append(x=2)
    with data.record_csv(tmp_path / "again.csv"):
        data.append(x=3)
    assert len(read_file(tmp_path / "again.csv")[1]) == 5


def test_write_failure_retains_row_and_rejects_more(tmp_path, monkeypatch):
    data = Dataset({"x": "X"})
    with data.record_csv(tmp_path / "failed.csv") as recording:
        with pytest.raises(RuntimeError), data.record_csv(tmp_path / "nested.csv"):
            pass
        with pytest.raises(ValueError):
            data.save_csv(recording.path, overwrite=True)

        def fail():
            raise OSError("disk full")

        monkeypatch.setattr(recording, "_flush", fail)
        with pytest.raises(OSError, match="disk full"):
            data.append(x=1)
        assert data.snapshot().rows == ((1,),)
        with pytest.raises(RuntimeError, match="failed"):
            data.append(x=2)
        assert len(data) == 1
        data.save_csv(tmp_path / "recovery.csv")
    data.append(x=2)
    assert read_file(tmp_path / "recovery.csv")[1] == [["X"], ["1"]]


def test_slow_io_does_not_block_snapshot(tmp_path, monkeypatch):
    data = Dataset({"x": "X"})
    entered, release = threading.Event(), threading.Event()
    with data.record_csv(tmp_path / "slow.csv") as recording:
        original = recording._flush

        def slow():
            entered.set()
            assert release.wait(5)
            original()

        monkeypatch.setattr(recording, "_flush", slow)
        worker = threading.Thread(target=lambda: data.append(x=1))
        worker.start()
        try:
            assert entered.wait(5)
            assert data.snapshot().rows == ((1,),)
        finally:
            release.set()
            worker.join(5)
        assert not worker.is_alive()


def test_concurrent_writers_and_export(tmp_path):
    data = Dataset({"x": "X"})

    def add(start):
        for index in range(start, start + 1000):
            data.append(x=index)

    with data.record_csv(tmp_path / "threads.csv"):
        workers = [threading.Thread(target=add, args=(start,)) for start in (0, 1000)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(10)
        assert all(not worker.is_alive() for worker in workers)
    rows = read_file(tmp_path / "threads.csv")[1][1:]
    assert [int(row[0]) for row in rows] == [row[0] for row in data.snapshot().rows]
    assert sorted(int(row[0]) for row in rows) == list(range(2000))


def test_flushed_rows_survive_process_exit(tmp_path):
    path = tmp_path / "killed.csv"
    script = "from plotlab import Dataset; import os, sys; d=Dataset({'x':'X'}); r=d.record_csv(sys.argv[1]); r.__enter__(); [d.append(x=i) for i in range(20)]; os._exit(7)"
    result = subprocess.run(
        ["uv", "run", "python", "-c", script, str(path)],
        check=False,
        capture_output=True,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    assert result.returncode == 7, result.stderr
    assert read_file(path)[1] == [["X"], *[[str(i)] for i in range(20)]]
