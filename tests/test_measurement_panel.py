"""The demo must keep recording when the visual display is frozen."""

import csv
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "notebooks"))
from measurement_panel_support import DemoPanel


def wait_for(predicate):
    deadline = time.monotonic() + 5
    while not predicate():
        assert time.monotonic() < deadline, "panel did not reach expected state"
        time.sleep(0.02)


def test_freeze_record_stop_resume(tmp_path):
    panel = DemoPanel(tmp_path / "measurement.csv")
    try:
        assert all(v["value"] == "—" for v in panel.readout.state["values"])
        panel.start()
        panel.start()  # Does not create another recording/worker.
        wait_for(lambda: panel.readout.state["sequence"] > 5)
        panel.freeze()
        frozen = [p.status()["last_sequence"] for p in panel.plots]
        recorded = panel.readout.state["recorded"]
        wait_for(lambda: panel.readout.state["recorded"] > recorded + 10)
        assert [p.status()["last_sequence"] for p in panel.plots] == frozen
        panel.request_stop()
        wait_for(lambda: panel.readout.state["phase"] == "停止済み")
        panel.stop()
        assert not panel.readout.state["error"]
        path = Path(panel.readout.state["path"])
        rows = list(
            csv.reader(
                line
                for line in path.read_text(encoding="utf-8").splitlines()
                if not line.startswith("#")
            )
        )
        assert len(rows) - 1 == len(panel.data) == panel.readout.state["recorded"]
        panel.resume()
        assert all(p.status()["last_sequence"] == len(panel.data) for p in panel.plots)
        panel.start()
        wait_for(lambda: panel.readout.state["path"] != str(path))
        panel.stop()
        assert panel.readout.state["recorded"] == len(panel.data)
    finally:
        panel.close()
        panel.close()


def test_recording_failure_is_visible(tmp_path):
    panel = DemoPanel(tmp_path / "missing" / "measurement.csv")
    try:
        panel.start()
        wait_for(lambda: panel.readout.state["phase"] == "エラー停止")
        assert "FileNotFoundError" in panel.readout.state["error"]
        assert panel.readout.state["recorded"] == 0
    finally:
        panel.close()
