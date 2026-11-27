"""Thread-safe, append-only measurement records."""

import json
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from threading import Lock


@dataclass(frozen=True)
class Snapshot:
    """Detached rows and their one-based sequence numbers, in column order."""

    columns: tuple[str, ...]
    sequences: tuple[int, ...]
    rows: tuple[tuple, ...]


class Dataset:
    """Store all scalar rows, independently of plotting.

    Metadata is editable, but not concurrently. CSV sessions capture it at
    entry. CSV write failures retain the offending row in memory and reject
    subsequent appends until session exit. Do not retry that row with append;
    export to another file to recover it.
    """

    def __init__(self, columns, metadata=None):
        if not isinstance(columns, Mapping) or not columns:
            raise ValueError("columns must be a nonempty mapping of keys to labels")
        self._columns = dict(columns)
        if any(not isinstance(key, str) or not key.isidentifier() for key in columns):
            raise ValueError("column keys must be Python identifiers")
        labels = tuple(columns.values())
        if any(not isinstance(label, str) or not label.strip() for label in labels):
            raise ValueError("column labels must be nonempty strings")
        if len(set(labels)) != len(labels):
            raise ValueError("column labels must be unique")
        self.metadata = deepcopy({} if metadata is None else metadata)
        self._metadata_copy()
        self.created_at = datetime.now().astimezone()
        self._rows = []
        self._data_lock = Lock()
        self._append_lock = Lock()
        self._recording = None

    def _metadata_copy(self):
        metadata = deepcopy(self.metadata)
        # Reject cycles and unsupported values before walking nested keys.
        json.dumps(metadata, allow_nan=False)

        def validate_keys(value):
            if isinstance(value, dict):
                if any(not isinstance(key, str) for key in value):
                    raise ValueError("metadata keys must be strings")
                for item in value.values():
                    validate_keys(item)
            elif isinstance(value, (list, tuple)):
                for item in value:
                    validate_keys(item)

        if not isinstance(metadata, dict):
            raise TypeError("metadata must be a dictionary")
        validate_keys(metadata)
        return metadata

    def columns(self, *, labels=False):
        """Return immutable column keys or display labels in definition order."""
        return tuple(self._columns.values() if labels else self._columns)

    def __len__(self):
        with self._data_lock:
            return len(self._rows)

    def append(self, /, **values):
        """Validate and store a complete row, then synchronously record it."""
        if values.keys() != self._columns.keys():
            raise ValueError(f"expected columns {self.columns()}, got {tuple(values)}")
        row = tuple(values[key] for key in self._columns)
        if any(
            value is not None and not isinstance(value, (str, bool, int, float))
            for value in row
        ):
            raise TypeError("values must be scalar str/bool/int/float or None")
        with self._append_lock:
            recording = self._recording
            if recording is not None:
                recording._check()
            with self._data_lock:
                self._rows.append(row)
            if recording is not None:
                recording._write(row)

    def snapshot(self, *, after=0, limit=None):
        """Read rows after a sequence, optionally restricted to the latest N."""
        if isinstance(after, bool) or not isinstance(after, int) or after < 0:
            raise ValueError("after must be a nonnegative integer")
        if limit is not None and (
            isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0
        ):
            raise ValueError("limit must be a positive integer or None")
        with self._data_lock:
            end = len(self._rows)
            start = min(after, end)
            if limit is not None:
                start = max(start, end - limit)
            rows = tuple(self._rows[start:end])
        return Snapshot(self.columns(), tuple(range(start + 1, end + 1)), rows)

    def save_csv(
        self, path, *, timestamp=False, include_metadata=True, overwrite=False
    ):
        """Export a consistent snapshot; return its Path. No overwrite by default."""
        from .csv_io import export_csv

        return export_csv(
            self,
            path,
            timestamp=timestamp,
            include_metadata=include_metadata,
            overwrite=overwrite,
        )

    def record_csv(
        self, path, *, timestamp=False, include_metadata=True, flush_interval=0.0
    ):
        """Create a recording context including all existing rows on entry.

        Default: flush each row. Positive intervals are checked on append,
        not by a timer. Exit closes the file. No power-loss guarantee/fsync.
        """
        from .csv_io import CsvRecording

        return CsvRecording(self, path, timestamp, include_metadata, flush_interval)
