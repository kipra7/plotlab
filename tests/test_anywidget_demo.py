import csv
import importlib.util
import time
from pathlib import Path


def test_demo_records_with_no_frontend_and_stops(tmp_path):
    path = Path(__file__).resolve().parents[1] / "notebooks/anywidget_jupyter.py"
    spec = importlib.util.spec_from_file_location("anywidget_jupyter", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    demo = module.WidgetDemo(csv_path=tmp_path / "test.csv")
    try:
        assert demo.start()
        assert not demo.start()
        time.sleep(0.35)
        demo.stop()
        state = demo.status()
        assert state["samples"] > 0 and not state["errors"] and not state["running"]
        assert demo.start()
        time.sleep(0.1)
        demo.stop()
        restarted = demo.status()
        assert restarted["samples"] > state["samples"]
        assert restarted["csv"] != state["csv"]
        for recorded_state in (state, restarted):
            with Path(recorded_state["csv"]).open(encoding="utf-8", newline="") as file:
                lines = [line for line in file if not line.startswith("# ")]
                assert len(list(csv.reader(lines))) - 1 == recorded_state["samples"]
    finally:
        demo.close()
