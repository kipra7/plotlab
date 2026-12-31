"""Environment-independent latest-row readout and update control."""

import builtins
import math
import threading
import time
import warnings

from . import _display, _views
from .dataset import Dataset


class LatestValue:
    """Show one numeric Dataset column, without owning acquisition or CSV.

    show() displays; start() begins polling. stop() reflects the latest value
    before stopping. close() is terminal. Missing values are displayed as '—'.
    """

    _STOP_TIMEOUT = 5.0

    def __init__(self, data, *, column, refresh_hz=2, format=".6g", name=None):
        if not isinstance(data, Dataset):
            raise TypeError("data must be a Dataset")
        columns = data.columns()
        if column not in columns:
            raise ValueError(f"column must be a key from {columns}")
        if (
            isinstance(refresh_hz, bool)
            or not isinstance(refresh_hz, (int, float))
            or not math.isfinite(refresh_hz)
            or refresh_hz <= 0
        ):
            raise ValueError("refresh_hz must be a positive finite number")
        if not isinstance(format, str):
            raise TypeError("format must be a numeric format specification string")
        # Both float formats ('.4f') and integer formats ('04d') are supported.
        try:
            builtins.format(0.0, format)
        except ValueError:
            builtins.format(0, format)
        try:
            from ._value_widget import ValueWidget
        except ImportError as error:
            raise ImportError(
                "LatestValue requires widget dependencies: install plotlab[widgets]"
            ) from error

        self._data, self._column = data, column
        self._index = columns.index(column)
        self._refresh_hz, self._format = refresh_hz, format
        self._widget = ValueWidget(label=data.columns(labels=True)[self._index])
        self._lock = threading.RLock()
        self._lifecycle = threading.RLock()
        self._stop = threading.Event()
        self._thread = None
        self._closed = False
        self._last_sequence = 0
        self._last_error = None
        self._view = None
        try:
            _views.register(self, name)
        except BaseException:
            self.close()
            raise

    def _check_open(self):
        if self._closed:
            raise RuntimeError("LatestValue is closed; create a new instance")

    @property
    def widget(self):
        """Return the stable AnyWidget, reflecting existing data without starting."""
        with self._lock:
            self.update()
            return self._widget

    def show(self):
        """Display in the calling cell; do not start periodic updates."""
        with self._lock:
            self._check_open()
            _display.show(self)

    def update(self):
        """Read only the latest row; send text only when it changes."""
        with self._lock:
            self._check_open()
            if len(self._data) == self._last_sequence:
                return
            try:
                snapshot = self._data.snapshot(limit=1)
                value = snapshot.rows[-1][self._index]
                if value is None:
                    text = "—"
                elif isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise TypeError(
                        f"column {self._column!r} must contain numeric values or None"
                    )
                elif isinstance(value, float) and not math.isfinite(value):
                    text = "—"
                else:
                    text = builtins.format(value, self._format)
                if text != self._widget.text:
                    self._widget.text = text
                self._last_sequence = snapshot.sequences[-1]
                self._last_error = None
            except Exception as error:
                # Avoid showing an old valid number as if it were current.
                if self._widget.text != "—":
                    self._widget.text = "—"
                self._last_error = f"{type(error).__name__}: {error}"
                raise

    def start(self):
        """Start at most one worker, including after a stop or render error."""
        with self._lifecycle:
            self._check_open()
            if self._thread is not None and self._thread.is_alive():
                if self._stop.is_set() or getattr(self._thread, "should_exit", False):
                    self._join()
                else:
                    return
            self._stop.clear()
            self._thread = _display.thread_factory()(
                target=self._run, daemon=True, name="plotlab-latest-value"
            )
            self._thread.start()

    def _run(self):
        try:
            while not self._stop.is_set() and not _display.exiting():
                started = time.monotonic()
                self.update()
                # Skip missed frames and promptly notice marimo cancellation.
                deadline = max(started + 1 / self._refresh_hz, time.monotonic())
                while not self._stop.is_set() and not _display.exiting():
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    self._stop.wait(min(remaining, 0.1))
        except Exception as error:  # noqa: BLE001 -- isolate display from acquisition
            with self._lock:
                self._last_error = f"{type(error).__name__}: {error}"
            warnings.warn(f"LatestValue stopped: {error}", RuntimeWarning, stacklevel=2)
        finally:
            self._stop.set()

    def _join(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self._STOP_TIMEOUT)
            if self._thread.is_alive():
                raise TimeoutError(
                    "value worker is still stopping; no replacement worker was started"
                )

    def stop(self):
        """Stop the worker, then reflect the latest row. May be called again."""
        with self._lifecycle:
            if not self._closed:
                self._join()
                self.update()

    def close(self):
        """Stop without a final update and dispose the widget. Idempotent."""
        with self._lifecycle:
            if not self._closed:
                self._join()
                with self._lock:
                    self._widget.close()
                    self._view = None
                    self._closed = True

    def status(self):
        with self._lock:
            return {
                "running": self._thread is not None and self._thread.is_alive(),
                "closed": self._closed,
                "column": self._column,
                "total_rows": len(self._data),
                "last_sequence": self._last_sequence,
                "last_error": self._last_error,
                "refresh_hz": self._refresh_hz,
            }

    def _repr_mimebundle_(self, **kwargs):
        with self._lock:
            self.update()
            return self._widget._repr_mimebundle_(**kwargs)

    def _display_(self):
        with self._lock:
            self.update()
            if self._view is None:
                self._view = _display.display_view(self._widget)
            return self._view
