"""Demo-only panel components; not part of plotlab's public API."""

import math
import threading
import time

import anywidget
import traitlets

from plotlab import Dataset, RealtimePlot


class LiveReadout(anywidget.AnyWidget):
    """Small numeric indicators and recording status, without a plotting engine."""

    state = traitlets.Dict().tag(sync=True)
    _esm = """
    export default { render({model, el}) {
      el.classList.add('measurement-readout');
      const values = document.createElement('div'); values.className = 'values';
      const status = document.createElement('div'); status.className = 'status';
      const path = document.createElement('div'); path.className = 'path';
      const error = document.createElement('div'); error.className = 'error';
      el.append(values, status, path, error);
      function draw() {
        const s = model.get('state');
        values.replaceChildren();
        for (const item of s.values || []) {
          const card = document.createElement('div'); card.className = 'value-card';
          const label = document.createElement('div'); label.textContent = item.label;
          const number = document.createElement('strong'); number.textContent = item.value;
          card.append(label, number); values.append(card);
        }
        status.textContent = s.summary || '開始前';
        path.textContent = 'CSV: ' + (s.path || '未作成');
        error.textContent = s.error || '';
        el.dataset.sequence = String(s.sequence || 0);
        el.dataset.recorded = String(s.recorded || 0);
        el.dataset.phase = s.phase || '開始前';
      }
      model.on('change:state', draw); draw();
      return () => model.off('change:state', draw);
    }};
    """
    _css = """
    .measurement-readout {font: inherit; padding: 12px; border: 1px solid #8885;
      border-radius: 8px;}
    .measurement-readout .values {display: flex; flex-wrap: wrap; gap: 12px;}
    .measurement-readout .value-card {flex: 1; min-width: 140px; padding: 10px;
      background: #8881; border-radius: 6px;}
    .measurement-readout strong {display: block; font-size: 1.6em;
      font-variant-numeric: tabular-nums;}
    .measurement-readout .status {margin-top: 12px; white-space: pre-wrap;}
    .measurement-readout .path {margin-top: 6px; overflow-wrap: anywhere;}
    .measurement-readout .error {color: #d54b4b; white-space: pre-wrap;}
    """


class DemoPanel:
    """100 Hz mock acquisition + independent 2 Hz display, for this sample only.

    Each start creates a timestamped CSV containing existing and new rows.
    A failed append may retain an unrecorded row in Dataset; counts stay distinct.
    """

    def __init__(self, csv_path):
        self.data = Dataset(
            {
                "time": "Time (s)",
                "voltage": "Voltage (V)",
                "current": "Current (A)",
                "temperature": "Temperature (K)",
            },
            metadata={"measurement": "Panel demo", "sample": "Simulated sample"},
        )
        self.plots = (
            RealtimePlot(self.data, x="time", y="temperature"),
            RealtimePlot(self.data, x="voltage", y="current"),
        )
        self.plots[0].configure(title="温度の時間変化")
        self.plots[1].configure(title="I–V特性")
        self.readout = LiveReadout()
        self.csv_path = csv_path
        self._lock = threading.RLock()
        self._render_lock = threading.RLock()
        self._stop = threading.Event()
        self._finished = threading.Event()
        self._acquisition = self._display = None
        self._origin = time.monotonic()
        self._frozen = False
        self._phase, self._recording = "開始前", "未開始"
        self._path, self._error, self._render_error = "", "", ""
        self._recorded, self._last_sample = 0, None
        self._closed = False
        self.publish()

    def start(self, thread_factory=threading.Thread):
        if self._closed:
            raise RuntimeError("panel is closed")
        if self._acquisition is not None and self._acquisition.is_alive():
            if getattr(self._acquisition, "should_exit", False):
                self.stop()
            else:
                return
        self._join()
        self._stop.clear()
        self._finished.clear()
        with self._lock:
            self._phase, self._recording = "取得中", "開始処理中"
            self._error = ""
        self._acquisition = thread_factory(target=self._acquire, daemon=True)
        self._display = thread_factory(target=self._refresh, daemon=True)
        self._acquisition.start()
        self._display.start()

    def request_stop(self):
        """Cooperative request; CSV is closed by the acquisition worker."""
        with self._lock:
            if self._acquisition is not None and self._acquisition.is_alive():
                self._phase = "停止要求中"
        self._stop.set()
        self.publish()

    def _acquire(self):
        try:
            with self.data.record_csv(self.csv_path, timestamp=True) as recording:
                with self._lock:
                    self._path = str(recording.path)
                    self._recorded = len(self.data)
                    self._recording = "記録中（毎行flush）"
                while not self._stop.is_set() and not getattr(
                    threading.current_thread(), "should_exit", False
                ):
                    elapsed = time.monotonic() - self._origin
                    voltage = math.sin(elapsed * 2)
                    self.data.append(
                        time=elapsed,
                        voltage=voltage,
                        current=voltage * 0.001,
                        temperature=300 + 0.5 * math.sin(elapsed * 0.3),
                    )
                    with self._lock:
                        self._recorded += 1
                        self._last_sample = time.monotonic()
                    self._stop.wait(0.01)
            with self._lock:
                self._phase, self._recording = "停止済み", "記録終了（CSVを閉じました）"
        except Exception as error:  # noqa: BLE001 -- visible demo diagnostics
            with self._lock:
                self._phase, self._recording = "エラー停止", "記録エラー"
                self._error = f"{type(error).__name__}: {error}"
        finally:
            self._finished.set()

    def _refresh(self):
        # No marimo refresh timer: readout and plots share an independent worker.
        while not getattr(threading.current_thread(), "should_exit", False):
            self.publish()
            if self._finished.wait(0.5):
                self.publish()
                return

    def publish(self):
        with self._render_lock:
            if not self._frozen:
                try:
                    for plot in self.plots:
                        plot.update()
                    self._render_error = ""
                except Exception as error:  # noqa: BLE001 -- acquisition must continue
                    self._render_error = f"描画エラー: {type(error).__name__}: {error}"
            snapshot = self.data.snapshot(limit=1)
            row = (
                dict(zip(snapshot.columns, snapshot.rows[0], strict=True))
                if snapshot.rows
                else {}
            )
            with self._lock:
                age = (
                    "—"
                    if self._last_sample is None
                    else f"{time.monotonic() - self._last_sample:.1f} s"
                )
                self.readout.state = {
                    "values": [
                        {
                            "label": label,
                            "value": f"{row[key]:.{digits}f}" if key in row else "—",
                        }
                        for key, label, digits in (
                            ("voltage", "Voltage (V)", 4),
                            ("current", "Current (A)", 6),
                            ("temperature", "Temperature (K)", 3),
                        )
                    ],
                    "sequence": snapshot.sequences[-1] if snapshot.sequences else 0,
                    "recorded": self._recorded,
                    "phase": self._phase,
                    "summary": (
                        f"{self._phase} / {self._recording}\n"
                        f"取得: {len(self.data)} 行 / CSV記録: {self._recorded} 行 / 最終取得から: {age}\n"
                        f"グラフ: {'表示固定中' if self._frozen else '最新データへ追従'} / 数値・状態表示: 2 Hz"
                    ),
                    "path": self._path,
                    "error": "\n".join(filter(None, (self._error, self._render_error))),
                }

    def freeze(self):
        with self._render_lock:
            self._frozen = True
            self.publish()

    def resume(self):
        with self._render_lock:
            self._frozen = False
            self.publish()

    def _join(self):
        for worker in (self._acquisition, self._display):
            if worker is not None:
                worker.join(timeout=5)
                if worker.is_alive():
                    raise TimeoutError("panel worker is still stopping")

    def stop(self):
        self.request_stop()
        self._join()
        self.publish()

    def close(self):
        if not self._closed:
            self.stop()
            for plot in self.plots:
                plot.close()
            self.readout.close()
            self._closed = True
