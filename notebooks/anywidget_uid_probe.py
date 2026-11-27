# %% 1. このブロック全体を最初のセルへコピー。
"""Minimal frontend probe: no Dataset, CSV, acquisition, or worker threads."""

import json
import platform
from collections import deque
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

import anywidget
import plotly.graph_objects as go
import traitlets
from IPython.display import display


class CounterProbe(anywidget.AnyWidget):
    """A Plotly-free control. Click the button to test browser -> Python."""

    value = traitlets.Int(0).tag(sync=True)
    received = traitlets.Int(0)
    _esm = """
    export default {render({model, el}) {
        const button = document.createElement('button');
        const update = () => button.textContent = `Counter: ${model.get('value')}`;
        button.onclick = () => {model.set('value', model.get('value') + 1); model.save_changes();};
        model.on('change:value', update);
        el.appendChild(button); update();
        return () => {model.off('change:value', update); button.onclick = null;};
    }};
    """

    def set_state(self, sync_data):
        if "value" in sync_data:
            self.received += 1
        return super().set_state(sync_data)


class RecordingFigure(go.FigureWidget):
    """Observe incoming state, then run the original handler unchanged.

    Plotly's private message names are used only for this diagnostic.
    Exceptions are recorded and re-raised, never hidden or repaired.
    """

    def __init__(self, *args, **kwargs):
        object.__setattr__(self, "probe_events", deque(maxlen=100))
        object.__setattr__(self, "probe_errors", [])
        object.__setattr__(self, "probe_received", 0)
        object.__setattr__(self, "probe_missing_uid", 0)
        super().__init__(*args, **kwargs)

    def set_state(self, sync_data):
        message = sync_data.get("_js2py_traceDeltas")
        if isinstance(message, dict):
            deltas = message.get("trace_deltas", [])
            missing = sum("uid" not in delta for delta in deltas)
            self.probe_received += 1
            self.probe_missing_uid += missing
            self.probe_events.append(
                {
                    "trace_edit_id": message.get("trace_edit_id"),
                    "python_trace_edit_id": self._last_trace_edit_id,
                    "python_uids": [trace.uid for trace in self.data],
                    "delta_keys": [sorted(delta) for delta in deltas],
                    "received_uids": [delta.get("uid") for delta in deltas],
                }
            )
        try:
            return super().set_state(sync_data)
        except Exception as error:
            self.probe_errors.append(f"{type(error).__name__}: {error}")
            raise


class UidProbe:
    CASES = ("counter", "empty-one", "seeded-one", "empty-two", "seeded-two")

    def __init__(self, case="empty-one"):
        if case not in self.CASES:
            raise ValueError(f"case must be one of {self.CASES}")
        self.case = case
        self.updates = 0
        self.counter = CounterProbe() if case == "counter" else None
        self.figures = []
        if self.counter is None:
            points = [0.0] if case.startswith("seeded") else []
            for index in range(2 if case.endswith("two") else 1):
                figure = RecordingFigure(go.Scatter(x=points, y=points, mode="lines"))
                figure.update_layout(title=f"{case}: figure {index + 1}", height=250)
                self.figures.append(figure)

    @property
    def widgets(self):
        return [self.counter] if self.counter is not None else self.figures

    def update(self):
        self.updates += 1
        if self.counter is not None:
            self.counter.value += 1
        for figure in self.figures:
            with figure.batch_update():
                figure.data[0].x = [0, 1, 2]
                figure.data[0].y = [self.updates, 1, 0]
                figure.layout.title.text = f"{self.case}: update #{self.updates}"

    def report(self, frontend="unspecified"):
        figures = [
            {
                "received": figure.probe_received,
                "missing_uid": figure.probe_missing_uid,
                "errors": list(figure.probe_errors),
                "events": list(figure.probe_events),
            }
            for figure in self.figures
        ]
        failed = any(f["missing_uid"] or f["errors"] for f in figures)
        observed = (
            bool(self.counter.received)
            if self.counter is not None
            else bool(figures) and all(f["received"] for f in figures)
        )
        return {
            "case": self.case,
            "frontend": frontend,
            "python": platform.python_version(),
            "platform": platform.platform(),
            "versions": {
                name: version(name)
                for name in ("plotly", "anywidget", "ipywidgets", "ipykernel")
            },
            "updates": self.updates,
            "status": "failed"
            if failed
            else "no_error_observed"
            if observed
            else "inconclusive",
            "counter_value": self.counter.value if self.counter is not None else None,
            "counter_received": self.counter.received
            if self.counter is not None
            else None,
            "figures": figures,
        }

    def save_report(self, frontend):
        path = Path(f"uid_probe_{self.case}_{datetime.now():%Y%m%d_%H%M%S_%f}.json")
        with path.open("x", encoding="utf-8") as file:
            json.dump(self.report(frontend), file, ensure_ascii=False, indent=2)
        return path.resolve()

    def close(self):
        for widget in self.widgets:
            widget.close()


class UidComparison:
    """Capture counter and seeded-one before/after a single Python update."""

    def __init__(self, frontend="vscode-jupyter"):
        self.frontend = frontend
        self.counter = UidProbe("counter")
        self.seeded = UidProbe("seeded-one")
        self.phases = {}

    @property
    def widgets(self):
        return [*self.counter.widgets, *self.seeded.widgets]

    def capture(self, phase):
        if phase not in ("initial", "after_update"):
            raise ValueError("phase must be initial or after_update")
        if phase == "initial" and (self.counter.updates or self.seeded.updates):
            raise RuntimeError(
                "initial must be captured before updating; create a new comparison"
            )
        if phase == "after_update" and "initial" not in self.phases:
            raise RuntimeError("capture initial first")
        reports = {
            "counter": self.counter.report(self.frontend),
            "seeded-one": self.seeded.report(self.frontend),
        }
        seeded = reports["seeded-one"]
        if seeded["status"] != "failed" and not any(
            event["received_uids"] and all(event["received_uids"])
            for event in seeded["figures"][0]["events"]
        ):
            seeded["status"] = "inconclusive"
        if phase == "after_update":
            for case, report in reports.items():
                before = self.phases["initial"][case]
                if report["status"] == "failed":
                    continue
                if case == "counter":
                    observed = (
                        report["counter_received"] > 0
                        and before["status"] == "no_error_observed"
                        and report["counter_value"] == before["counter_value"] + 1
                        and report["updates"] == before["updates"] + 1
                    )
                else:
                    observed = (
                        report["updates"] == before["updates"] + 1
                        and report["figures"][0]["received"]
                        > before["figures"][0]["received"]
                        and any(
                            event["received_uids"]
                            and all(event["received_uids"])
                            and event["trace_edit_id"]
                            == self.seeded.figures[0]._last_trace_edit_id
                            for event in report["figures"][0]["events"]
                        )
                    )
                if not observed:
                    report["status"] = "inconclusive"
        self.phases[phase] = reports
        return reports

    def update(self):
        if "initial" not in self.phases:
            raise RuntimeError("capture initial first")
        if self.counter.updates or self.seeded.updates:
            raise RuntimeError("update once only; wait and capture after_update")
        self.counter.update()
        self.seeded.update()

    def report(self):
        return {
            "comparison": "counter_vs_seeded-one",
            "frontend": self.frontend,
            "phases": self.phases,
        }

    def save_report(self):
        path = Path(
            f"uid_compare_counter_seeded-one_{datetime.now():%Y%m%d_%H%M%S_%f}.json"
        )
        with path.open("x", encoding="utf-8") as file:
            json.dump(self.report(), file, ensure_ascii=False, indent=2)
        return path.resolve()

    def close(self):
        self.counter.close()
        self.seeded.close()


# %% 2. ケースを変更してこのセルを実行。表示後は1秒程度待つ。
# counter / empty-one / seeded-one / empty-two / seeded-two
if __name__ == "__main__":
    if "probe" in globals():
        globals()["probe"].close()
    probe = UidProbe(case="empty-one")
    display(*probe.widgets)

# %% 3. 初期表示の結果を確認。counterの場合は先に画面のボタンもクリックする。
if __name__ == "__main__":
    print(
        json.dumps(
            probe.report(frontend="vscode-jupyter"), ensure_ascii=False, indent=2
        )
    )

# %% 4. 更新してから1秒程度待ち、セル3を再実行する。
if __name__ == "__main__":
    probe.update()
    # 同じWidgetの再表示も調べる場合: display(*probe.widgets)

# %% 5. 記録保存・片付け。通常のJupyterLabではfrontend="jupyterlab"とする。
if __name__ == "__main__":
    print(probe.save_report(frontend="vscode-jupyter"))
    probe.close()
