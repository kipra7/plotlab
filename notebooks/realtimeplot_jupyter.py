# %% 1. 定義。このブロック全体を最初のセルへコピー。
"""Public RealtimePlot API demo; importing starts no acquisition."""

import math
import threading
import time

from plotlab import Dataset, RealtimePlot


class MockMeasurement:
    """Demo-only acquisition. The plots do not own this worker or CSV."""

    def __init__(self, csv_path="realtimeplot_measurement.csv"):
        self.data = Dataset(
            {"time": "Time (s)", "voltage": "Voltage (V)", "current": "Current (A)"}
        )
        self.csv_path = csv_path
        self.saved_path = ""
        self.error = None
        self._stop = threading.Event()
        self._thread = None
        self._origin = time.perf_counter()

    def start(self, thread_factory=threading.Thread):
        if self._thread is not None and self._thread.is_alive():
            if getattr(self._thread, "should_exit", False):
                self.stop()
            else:
                return
        self._stop.clear()
        self.error = None
        self._thread = thread_factory(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        origin = self._origin
        try:
            with self.data.record_csv(self.csv_path, timestamp=True) as recording:
                self.saved_path = str(recording.path)
                while not self._stop.is_set() and not getattr(
                    threading.current_thread(), "should_exit", False
                ):
                    elapsed = time.perf_counter() - origin
                    voltage = math.sin(elapsed * 3)
                    self.data.append(
                        time=elapsed, voltage=voltage, current=voltage * 0.001
                    )
                    self._stop.wait(0.01)
        except Exception as error:  # noqa: BLE001 -- diagnostic for the demo worker
            self.error = f"{type(error).__name__}: {error}"

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            if self._thread.is_alive():
                raise TimeoutError("measurement is still stopping")


# %% 2. 作成・表示。再実行前に古い測定と図を閉じる。
if __name__ == "__main__":
    if "measurement" in globals():
        globals()["measurement"].stop()
        for _old in globals().get("plots", ()):
            _old.close()
    measurement = MockMeasurement()
    plots = (
        RealtimePlot(measurement.data, x="time", y="voltage"),
        RealtimePlot(measurement.data, x="voltage", y="current"),
    )
    for _plot in plots:
        _plot.show()  # 最初は線のない2枚の図。セル末尾にplotを置く方法も使える。

# %% 3. 図が表示されてから開始。
if __name__ == "__main__":
    for _plot in plots:
        _plot.start()
    measurement.start()

# %% 4. 1枚目だけ停止。2枚目・取得・CSVは継続する。
if __name__ == "__main__":
    plots[0].stop()
    print(plots[0].status())
    # 再開は plots[0].start()。1回だけ反映する場合は plots[0].update()。

# %% 5. 測定終了、最後のデータまで図に反映。
if __name__ == "__main__":
    measurement.stop()
    for _plot in plots:
        _plot.stop()
    print(measurement.saved_path, measurement.error)
    print([_plot.status() for _plot in plots])
    # 詳細設定例: plots[0].figure.update_layout(template="simple_white", height=400)
    # 再表示: plots[0].show()。使い終えたら各plot.close()。
