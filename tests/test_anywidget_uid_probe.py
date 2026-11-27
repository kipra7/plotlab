"""Check that the diagnostic detects malformed messages without masking errors."""

import importlib.util
import json
from pathlib import Path

import pytest


@pytest.fixture
def probe_module():
    path = Path(__file__).resolve().parents[1] / "notebooks/anywidget_uid_probe.py"
    spec = importlib.util.spec_from_file_location("anywidget_uid_probe", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_missing_uid_is_recorded_and_still_raises(probe_module):
    probe = probe_module.UidProbe()
    figure = probe.figures[0]
    try:
        with pytest.raises(KeyError, match="uid"):
            figure.set_state(
                {
                    "_js2py_traceDeltas": {
                        "trace_deltas": [{}],
                        "trace_edit_id": figure._last_trace_edit_id,
                    }
                }
            )
        report = probe.report("synthetic-message")
        assert report["status"] == "failed"
        assert report["figures"][0]["missing_uid"] == 1
        assert report["figures"][0]["errors"] == ["KeyError: 'uid'"]
        assert report["figures"][0]["events"][0]["python_uids"] == [figure.data[0].uid]
        json.dumps(report)
    finally:
        probe.close()


def test_valid_uid_and_unobserved_frontend_are_distinguished(probe_module):
    probe = probe_module.UidProbe("seeded-one")
    figure = probe.figures[0]
    try:
        assert probe.report()["status"] == "inconclusive"
        figure.set_state(
            {
                "_js2py_traceDeltas": {
                    "trace_deltas": [{"uid": figure.data[0].uid}],
                    "trace_edit_id": figure._last_trace_edit_id,
                }
            }
        )
        report = probe.report()
        assert report["status"] == "no_error_observed"
        assert not report["figures"][0]["missing_uid"]
        assert not report["figures"][0]["errors"]
    finally:
        probe.close()


def test_counter_requires_an_incoming_message(probe_module):
    probe = probe_module.UidProbe("counter")
    try:
        probe.update()
        assert probe.report()["status"] == "inconclusive"
        probe.counter.set_state({"value": 2})
        report = probe.report()
        assert report["status"] == "no_error_observed"
        assert report["counter_received"] == 1
        assert report["counter_value"] == 2
    finally:
        probe.close()


def test_comparison_keeps_initial_and_updated_notifications(
    probe_module, tmp_path, monkeypatch
):
    comparison = probe_module.UidComparison("synthetic-message")
    figure = comparison.seeded.figures[0]

    def acknowledge():
        figure.set_state(
            {
                "_js2py_traceDeltas": {
                    "trace_deltas": [{"uid": figure.data[0].uid}],
                    "trace_edit_id": figure._last_trace_edit_id,
                }
            }
        )

    try:
        with pytest.raises(RuntimeError, match="initial first"):
            comparison.update()
        assert comparison.capture("initial")["counter"]["status"] == "inconclusive"
        comparison.counter.counter.set_state({"value": 1})
        acknowledge()
        initial = comparison.capture("initial")
        assert all(r["status"] == "no_error_observed" for r in initial.values())
        comparison.update()
        assert (
            comparison.capture("after_update")["seeded-one"]["status"] == "inconclusive"
        )
        acknowledge()
        updated = comparison.capture("after_update")
        assert all(r["status"] == "no_error_observed" for r in updated.values())
        assert initial["counter"]["counter_value"] == 1
        assert updated["counter"]["counter_value"] == 2
        with pytest.raises(RuntimeError, match="once only"):
            comparison.update()
        monkeypatch.chdir(tmp_path)
        saved = json.loads(comparison.save_report().read_text(encoding="utf-8"))
        assert saved == comparison.report()
        assert set(saved["phases"]) == {"initial", "after_update"}
    finally:
        comparison.close()


def test_comparison_preserves_seeded_failure(probe_module):
    comparison = probe_module.UidComparison()
    try:
        figure = comparison.seeded.figures[0]
        with pytest.raises(KeyError, match="uid"):
            figure.set_state(
                {
                    "_js2py_traceDeltas": {
                        "trace_deltas": [{}],
                        "trace_edit_id": figure._last_trace_edit_id,
                    }
                }
            )
        result = comparison.capture("initial")
        assert result["counter"]["status"] == "inconclusive"
        assert result["seeded-one"]["status"] == "failed"
    finally:
        comparison.close()
