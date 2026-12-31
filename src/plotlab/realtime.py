"""Bounded, periodic views over a Dataset; acquisition remains independent."""

import math
import threading
import time
import warnings

from . import _display, _views
from .dataset import Dataset


def _positive(value, name, *, integer=False):
    if (
        isinstance(value, bool)
        or not isinstance(value, int if integer else (int, float))
        or value <= 0
        or not math.isfinite(value)
    ):
        raise ValueError(
            f"{name} must be a positive {'integer' if integer else 'finite number'}"
        )


class RealtimePlot:
    """Display numeric series sharing an x column without owning acquisition or CSV.

    Call show() or put the object at the end of a notebook cell, then call
    start(). stop() reflects the latest snapshot; close() is terminal.
    Plotly-specific customization via figure should be done while stopped.
    """

    _STOP_TIMEOUT = 5.0

    def __init__(
        self,
        data,
        *,
        x,
        y,
        refresh_hz=2,
        max_points=10000,
        backend="plotly",
        mode="lines",
        marker_size=6,
        name=None,
    ):
        if not isinstance(data, Dataset):
            raise TypeError("data must be a Dataset")
        columns = data.columns()
        ys = tuple(y) if isinstance(y, (list, tuple)) else (y,)
        if (
            not ys
            or any(key not in columns for key in ys)
            or x not in columns
            or len(set(ys)) != len(ys)
        ):
            raise ValueError(f"x and y must be column keys from {columns}")
        if backend != "plotly":
            raise ValueError("only backend='plotly' is currently supported")
        _positive(refresh_hz, "refresh_hz")
        _positive(max_points, "max_points", integer=True)
        from ._plotly import PlotlyBackend

        self._data = data
        self._indices = (columns.index(x), tuple(columns.index(key) for key in ys))
        labels = data.columns(labels=True)
        _positive(marker_size, "marker_size")
        self._backend = PlotlyBackend(
            labels[self._indices[0]],
            tuple(labels[i] for i in self._indices[1]),
            mode,
            marker_size,
        )
        self._refresh_hz, self._max_points = refresh_hz, max_points
        self._lock = threading.RLock()
        self._lifecycle = threading.RLock()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread = None
        self._closed = False
        self._last_sequence = 0
        self._dirty = False
        self._displayed_points = 0
        self._last_error = None
        self._view = None
        try:
            _views.register(self, name)
        except BaseException:
            self.close()
            raise

    def _check_open(self):
        if self._closed:
            raise RuntimeError("RealtimePlot is closed; create a new instance")

    @property
    def figure(self):
        with self._lock:
            self._check_open()
            return self._backend.figure

    def show(self):
        """Display below the calling notebook cell; do not start updates.

        Works in Jupyter and marimo, including inside a loop or function.
        Returns None so the cell's last expression adds no duplicate view.
        """
        with self._lock:
            self._check_open()
            _display.show(self)

    def update(self):
        """Reflect the latest window once; raise errors to the caller."""
        with self._lock:
            self._check_open()
            if len(self._data) == self._last_sequence and not self._dirty:
                return
            try:
                snapshot = self._data.snapshot(limit=self._max_points)
                count = self._backend.update(snapshot, *self._indices)
                self._last_sequence = (
                    snapshot.sequences[-1] if snapshot.sequences else 0
                )
                self._displayed_points = count
                self._dirty = False
                self._last_error = None
            except Exception as error:
                self._last_error = f"{type(error).__name__}: {error}"
                raise

    def start(self):
        """Start at most one worker. Does not display the widget."""
        with self._lifecycle:
            self._check_open()
            if self._thread is not None and self._thread.is_alive():
                if self._stop.is_set() or getattr(self._thread, "should_exit", False):
                    self._join()
                else:
                    return
            self._stop.clear()
            self._wake.clear()
            self._thread = _display.thread_factory()(
                target=self._run, daemon=True, name="plotlab-render"
            )
            self._thread.start()

    def _run(self):
        try:
            while not self._stop.is_set() and not _display.exiting():
                started = time.monotonic()
                self.update()
                with self._lock:
                    interval = 1 / self._refresh_hz
                # Skip missed frames. Poll marimo cancellation even at low Hz.
                deadline = max(started + interval, time.monotonic())
                while not self._stop.is_set() and not _display.exiting():
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or self._wake.wait(min(remaining, 0.1)):
                        break
                self._wake.clear()
        except Exception as error:  # noqa: BLE001 -- isolate worker failures from acquisition
            with self._lock:
                self._last_error = f"{type(error).__name__}: {error}"
            warnings.warn(
                f"RealtimePlot stopped: {error}", RuntimeWarning, stacklevel=2
            )
        finally:
            self._stop.set()

    def _join(self):
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=self._STOP_TIMEOUT)
            if self._thread.is_alive():
                raise TimeoutError(
                    "render worker is still stopping; no replacement worker was started"
                )

    def stop(self):
        """Join the worker, then reflect the latest data once."""
        with self._lifecycle:
            if not self._closed:
                self._join()
                self.update()

    def close(self):
        """Stop without a final render and dispose the widget. Idempotent."""
        with self._lifecycle:
            if not self._closed:
                self._join()
                with self._lock:
                    self._backend.close()
                    self._closed = True
                    self._view = None

    def configure(self, **options):
        """Change only supplied settings. None resets labels/ranges/color."""
        allowed = {
            "title",
            "xlabel",
            "ylabel",
            "xlim",
            "ylim",
            "grid",
            "line_color",
            "line_width",
            "mode",
            "marker_size",
            "refresh_hz",
            "max_points",
        }
        if options.keys() - allowed:
            raise TypeError(f"unknown settings: {sorted(options.keys() - allowed)}")
        for key in ("refresh_hz", "max_points", "line_width", "marker_size"):
            if key in options:
                _positive(options[key], key, integer=key == "max_points")
        for key in ("title", "xlabel", "ylabel", "line_color"):
            if (
                key in options
                and options[key] is not None
                and not isinstance(options[key], str)
            ):
                raise TypeError(f"{key} must be a string or None")
        if "grid" in options and not isinstance(options["grid"], bool):
            raise TypeError("grid must be bool")
        for key in ("xlim", "ylim"):
            if key in options and options[key] is not None:
                pair = options[key]
                if (
                    not isinstance(pair, (tuple, list))
                    or len(pair) != 2
                    or any(
                        isinstance(v, bool)
                        or not isinstance(v, (int, float))
                        or not math.isfinite(v)
                        for v in pair
                    )
                    or pair[0] >= pair[1]
                ):
                    raise ValueError(f"{key} must be an increasing finite pair or None")
        with self._lock:
            self._check_open()
            self._backend.configure(options)
            self._refresh_hz = options.get("refresh_hz", self._refresh_hz)
            if "max_points" in options and options["max_points"] != self._max_points:
                self._max_points = options["max_points"]
                self._dirty = True  # Rebuild the window even without appended rows.
                self.update()
            self._wake.set()

    def status(self):
        with self._lock:
            return {
                "running": self._thread is not None and self._thread.is_alive(),
                "closed": self._closed,
                "total_rows": len(self._data),
                "displayed_points": self._displayed_points,
                "last_sequence": self._last_sequence,
                "last_error": self._last_error,
                "refresh_hz": self._refresh_hz,
                "max_points": self._max_points,
            }

    def _repr_mimebundle_(self, **kwargs):
        with self._lock:
            self.update()
            return self._backend.figure._repr_mimebundle_(**kwargs)

    def _display_(self):
        with self._lock:
            self.update()
            if self._view is None:
                self._view = _display.display_view(self._backend.figure)
            return self._view
