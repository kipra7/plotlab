# %% 1. このブロックを最初のセルへコピーする（クラス末尾まで）。
"""Copy cells into JupyterLab; importing this module starts no workers."""

import math
import threading
import time

import plotly.graph_objects as go
from IPython.display import display

from plotlab import Dataset


class WidgetDemo:
    """Experimental controller; not the public RealtimePlot API.

    CSV records all samples; each figure independently displays recent points.
    One render worker owns both figures. No GUI work runs in acquisition.
    """

    def __init__(
        self, csv_path="anywidget_measurement.csv", refresh_hz=5, max_points=2000
    ):
        if refresh_hz <= 0 or max_points <= 0:
            raise ValueError("refresh_hz and max_points must be positive")
        self.data = Dataset(
            {"time": "Time (s)", "voltage": "Voltage (V)", "current": "Current (A)"},
            metadata={"measurement": "AnyWidget two-figure test"},
        )
        self.figures = (
            go.FigureWidget(go.Scatter(x=[], y=[], mode="lines")),
            go.FigureWidget(go.Scatter(x=[], y=[], mode="lines")),
        )
        for figure, title, x, y in zip(
            self.figures,
            ("Time - Voltage", "Voltage - Current"),
            ("Time (s)", "Voltage (V)"),
            ("Voltage (V)", "Current (A)"),
            strict=True,
        ):
            figure.update_layout(
                title=title,
                xaxis_title=x,
                yaxis_title=y,
                height=300,
                uirevision="keep-user-zoom",
            )
        self.csv_path = csv_path
        self.saved_path = ""
        self.refresh_hz = refresh_hz
        self.max_points = max_points
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._threads = []
        self._enabled = [True, True]
        self._sent = [0, 0]
        self._errors = []
        self._origin = time.perf_counter()
        self._closed = False

    def set_enabled(self, index, enabled):
        """Pause a figure; acquisition and the other figure continue."""
        with self._lock:
            self._enabled[index] = bool(enabled)

    def start(self, thread_factory=threading.Thread):
        """Start once. Repeated starts while running return False."""
        if self._closed:
            raise RuntimeError("closed demo: create a new instance")
        if any(thread.is_alive() for thread in self._threads):
            return False
        if not len(self.data):
            self._origin = time.perf_counter()
        self._stop.clear()
        self._threads = [
            thread_factory(target=target, daemon=True, name=name)
            for target, name in (
                (self._acquire, "plotlab-widget-acquire"),
                (self._render, "plotlab-widget-render"),
            )
        ]
        for thread in self._threads:
            thread.start()
        return True

    def _exiting(self):
        return self._stop.is_set() or getattr(
            threading.current_thread(), "should_exit", False
        )

    def _fail(self, error):
        with self._lock:
            self._errors.append(f"{type(error).__name__}: {error}")
        self._stop.set()

    def _acquire(self):
        try:
            with self.data.record_csv(self.csv_path, timestamp=True) as recording:
                self.saved_path = str(recording.path)
                deadline = time.perf_counter()
                while not self._exiting():
                    now = time.perf_counter()
                    if now < deadline:
                        self._stop.wait(min(deadline - now, 0.02))
                        continue
                    elapsed = now - self._origin
                    voltage = math.sin(2 * math.pi * 0.5 * elapsed)
                    self.data.append(
                        time=elapsed,
                        voltage=voltage,
                        current=voltage * 0.001 + 0.0001 * math.cos(elapsed),
                    )
                    # Skip missed acquisition slots, never fabricate catch-up data.
                    deadline += (int((now - deadline) / 0.01) + 1) * 0.01
        except Exception as error:  # noqa: BLE001 -- surface worker errors in diagnostics
            self._fail(error)
        finally:
            self._stop.set()

    def update_once(self):
        """Read one bounded snapshot for both figures at the render frequency."""
        snapshot = self.data.snapshot(limit=self.max_points)
        if not snapshot.rows:
            return
        sequence = snapshot.sequences[-1]
        times, voltages, currents = zip(*snapshot.rows, strict=True)
        for index, (figure, x, y, title) in enumerate(
            zip(
                self.figures,
                (times, voltages),
                (voltages, currents),
                ("Time - Voltage", "Voltage - Current"),
                strict=True,
            )
        ):
            with self._lock:
                ready = self._enabled[index] and self._sent[index] != sequence
            if not ready:
                continue
            with self._lock:
                self._sent[index] = sequence
            with figure.batch_update():
                figure.data[0].x = x
                figure.data[0].y = y
                figure.data[0].customdata = snapshot.sequences
                figure.layout.title.text = f"{title} | sample #{sequence}"

    def _render(self):
        try:
            while not self._exiting():
                self.update_once()
                self._stop.wait(1 / self.refresh_hz)
        except Exception as error:  # noqa: BLE001 -- surface worker errors in diagnostics
            self._fail(error)

    def status(self):
        with self._lock:
            result = {
                "sent": tuple(self._sent),
                "errors": tuple(self._errors),
                "enabled": tuple(self._enabled),
            }
        result.update(
            samples=len(self.data),
            csv=self.saved_path,
            running=any(thread.is_alive() for thread in self._threads),
        )
        return result

    def stop(self):
        """Join workers and close CSV; call from a notebook/control cell."""
        self._stop.set()
        for thread in self._threads:
            thread.join(timeout=5)
        if any(thread.is_alive() for thread in self._threads):
            raise RuntimeError("worker is still stopping; do not start a second demo")

    def close(self):
        self.stop()
        for figure in self.figures:
            figure.close()
        self._closed = True


# %% 2. 作成・表示。このブロックを次のセルへコピーする。
# 古いインスタンスを停止してから置換するので、セルの再実行でも二重起動しない。
if __name__ == "__main__":
    if "demo" in globals():
        globals()["demo"].close()
    demo = WidgetDemo()
    display(*demo.figures)

# %% 3. 開始。このブロックを次のセルへコピーする。
if __name__ == "__main__":
    demo.start()
    print(demo.status())

# %% 4. 計測中に別セルで試す。2枚目とCSVは継続する。
if __name__ == "__main__":
    demo.set_enabled(0, False)
    print(demo.status())
    # 再開: demo.set_enabled(0, True)

# %% 5. 停止・CSV確認。このブロックは停止したいときだけ実行する。
if __name__ == "__main__":
    demo.stop()
    print(demo.status())
    # 使い終えたら demo.close()。再開は demo.start()（新しいCSVを作る）。
