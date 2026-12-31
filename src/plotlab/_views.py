"""Notebook view lifecycle, independent of measurement and CSV recording."""

from threading import RLock
from weakref import WeakSet, WeakValueDictionary

_lock = RLock()
_views = WeakSet()
_named = WeakValueDictionary()


def register(view, name):
    with _lock:
        if name is not None:
            if not isinstance(name, str) or not name.strip():
                raise ValueError("name must be a nonempty string or None")
            previous = _named.get(name)
            if previous is not None:
                previous.close()
            _named[name] = view
        _views.add(view)


def _apply(method):
    with _lock:
        views = list(_views)
    failures = []
    for view in views:
        try:
            getattr(view, method)()
        except Exception as error:  # noqa: BLE001 -- finish cleanup, then report all errors
            failures.append(error)
    if failures:
        raise ExceptionGroup(f"Failed to {method} some views", failures)


def stop_all():
    """Stop all display workers and reflect the last data. Views can restart."""
    _apply("stop")


def close_all():
    """Dispose all displays, including those from earlier notebook cells."""
    _apply("close")
