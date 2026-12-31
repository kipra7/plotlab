"""CSV export and synchronous incremental recording using only the stdlib."""

import csv
import json
import math
from contextlib import ExitStack, contextmanager
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from time import monotonic


def timestamped_path(path):
    """Return a timestamped candidate Path without creating any file."""
    return _timestamped_path(Path(path), datetime.now().astimezone())


def _timestamped_path(path, now):
    return path.with_name(f"{path.stem}_{now:%Y%m%d_%H%M%S_%f}{path.suffix}")


def _prepare(data, path, timestamp, include_metadata):
    now = datetime.now().astimezone()
    path = _timestamped_path(Path(path), now) if timestamp else Path(path)
    header = ""
    if include_metadata:
        info = {
            "plotlab_format": 1,
            "dataset_created_at": data.created_at.isoformat(),
            "file_created_at": now.isoformat(),
            "columns": dict(
                zip(data.columns(), data.columns(labels=True), strict=True)
            ),
            "metadata": data._metadata_copy(),
        }
        header = "".join(
            f"# {key}: {json.dumps(value, ensure_ascii=False, allow_nan=False)}\n"
            for key, value in info.items()
        )
    return path, header


def _writer(file, data, header):
    file.write(header)
    # Quote '#' and multiline fields so comment-aware readers preserve them.
    writer = csv.writer(file, quoting=csv.QUOTE_ALL)
    writer.writerow(data.columns(labels=True))
    return writer


# Serialize only claims, not data transfer. Resolve symlinks, then compare
# file identities as well to catch hard links to active recordings.
_claim_lock = Lock()
_claimed = set()


@contextmanager
def _claim(path):
    with _claim_lock:
        if path in _claimed or (
            path.exists()
            and any(other.exists() and path.samefile(other) for other in _claimed)
        ):
            raise ValueError(f"CSV path is already in use: {path}")
        _claimed.add(path)
    try:
        yield
    finally:
        with _claim_lock:
            _claimed.remove(path)


def export_csv(data, path, *, timestamp, include_metadata, overwrite):
    path, header = _prepare(data, path, timestamp, include_metadata)
    target = path.resolve()
    with _claim(target):
        # Capture the boundary once. Rows are immutable and append-only.
        count = len(data)

        def write(file):
            writer = _writer(file, data, header)
            for start in range(0, count, 8192):
                with data._data_lock:
                    rows = data._rows[start : min(start + 8192, count)]
                writer.writerows(rows)

        if overwrite:
            # Close before replacement for Windows. The context also cleans
            # up the temporary file if writing, closing or replacing fails.
            with NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="",
                dir=target.parent,
                delete_on_close=False,
            ) as file:
                write(file)
                file.close()
                Path(file.name).replace(target)
        else:
            with target.open("x", encoding="utf-8", newline="") as file:
                write(file)
    return path


class CsvRecording:
    """Single-use session; I/O holds append ordering, not the data lock."""

    def __init__(self, data, path, timestamp, include_metadata, flush_interval):
        if (
            not isinstance(flush_interval, (int, float))
            or not math.isfinite(flush_interval)
            or flush_interval < 0
        ):
            raise ValueError("flush_interval must be finite and nonnegative")
        self._data = data
        self.path = Path(path)
        self._timestamp = timestamp
        self._include_metadata = include_metadata
        self._interval = flush_interval
        self._file = None
        self._error = None
        self._entered = False

    def __enter__(self):
        with self._data._append_lock:
            if self._entered or self._data._recording is not None:
                raise RuntimeError("a recording is active or this context was used")
            self._entered = True
            path, header = _prepare(
                self._data, self.path, self._timestamp, self._include_metadata
            )
            self.path = path.resolve()
            with ExitStack() as stack:
                stack.enter_context(_claim(self.path))
                file = stack.enter_context(
                    self.path.open("x", encoding="utf-8", newline="")
                )
                self._writer = _writer(file, self._data, header)
                self._writer.writerows(self._data.snapshot().rows)
                file.flush()
                self._file = file
                self._stack = stack.pop_all()
            self._last_flush = monotonic()
            self._data._recording = self
        return self

    def _check(self):
        if self._error is not None:
            raise RuntimeError(
                "CSV recording failed; exit context before appending"
            ) from self._error

    def _write(self, row):
        try:
            self._writer.writerow(row)
            if monotonic() - self._last_flush >= self._interval:
                self._flush()
        except BaseException as error:
            self._error = error
            raise

    def _flush(self):
        self._file.flush()
        self._last_flush = monotonic()

    def flush(self):
        """Flush pending Python buffers, without fsync."""
        with self._data._append_lock:
            self._check()
            if self._file is None:
                raise RuntimeError("recording is not open")
            try:
                self._flush()
            except BaseException as error:
                self._error = error
                raise

    def __exit__(self, exc_type, exc_value, traceback):
        with self._data._append_lock:
            try:
                self._stack.close()
            except BaseException as error:
                if exc_value is None:
                    raise
                exc_value.add_note(f"Closing CSV also failed: {error}")
            finally:
                self._file = None
                self._data._recording = None
        return False
