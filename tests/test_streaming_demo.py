"""The mock acquisition must make progress without any rendering or timer."""

import asyncio
import importlib.util
import threading
from itertools import pairwise
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def acquisition_type():
    # Importing marimo changes the Windows event loop policy. Keep that
    # notebook-specific setting from affecting Playwright in other tests.
    previous_policy = asyncio.get_event_loop_policy()
    notebook = Path(__file__).resolve().parents[1] / "notebooks/streaming_demo.py"
    spec = importlib.util.spec_from_file_location("streaming_demo", notebook)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
        _, definitions = module.acquisition_model.run()
    finally:
        asyncio.set_event_loop_policy(previous_policy)
    return definitions["DemoAcquisition"]


def test_acquisition_without_rendering_or_diagnostics(acquisition_type):
    source = acquisition_type(20)
    stop = threading.Event()
    enough_samples = threading.Event()

    def should_exit():
        if source.statistics()["measured"] >= 30:
            enough_samples.set()
        return stop.is_set()

    worker = threading.Thread(target=source.collect, args=(should_exit,))
    worker.start()
    try:
        assert enough_samples.wait(5), "Acquisition stalled without a UI timer"
        assert source.statistics()["active"]
        assert source.statistics()["rows"][0]["更新回数"] == 0
    finally:
        stop.set()
        worker.join(timeout=2)
    assert not worker.is_alive()
    assert not source.statistics()["active"]
    assert len(source.snapshot()) == 20
    rows = source.snapshot()
    assert all(right[0] == left[0] + 1 for left, right in pairwise(rows))
    assert source.snapshot(after=rows[-1][0]) == []


def test_fixed_signal_is_distinct_from_measured_samples(acquisition_type):
    source = acquisition_type(200)
    source.inject_test_signal()
    stats = source.statistics()
    assert stats["count"] == stats["injected"] == 100
    assert stats["measured"] == 0
    assert stats["rate"] == 0
    rows = source.snapshot()
    assert rows[0][2] == pytest.approx(0)
    assert rows[25][2] == pytest.approx(1)
    source.active = True
    with pytest.raises(RuntimeError, match="停止"):
        source.inject_test_signal()
