"""The Plotly implementation; no Plotly imports until construction."""

import math


class PlotlyBackend:
    def __init__(self, xlabel, series, mode, marker_size):
        try:
            import anywidget  # noqa: F401 -- FigureWidget's optional dependency
            import plotly.graph_objects as go
        except ImportError as error:
            raise ImportError(
                "RealtimePlot requires plotlab[plotly]. Install the plotly extra."
            ) from error
        self._go = go
        self._series = series
        self._style = self._validate_style(
            {"mode": mode, "marker_size": marker_size, "line_width": 2}
        )
        ylabel = ", ".join(series)
        self.figure = go.FigureWidget()
        self.figure.update_layout(
            template="plotly_white",
            uirevision="plotlab-keep-view",
            xaxis_title=xlabel,
            yaxis_title=ylabel,
        )
        self._labels = (xlabel, ylabel)

    def _validate_style(self, style):
        if style["mode"] not in ("lines", "markers", "lines+markers"):
            raise ValueError("mode must be lines, markers or lines+markers")
        # Plotly validates colors even when no trace exists yet.
        self._go.Scatter(**style)
        return style

    @staticmethod
    def _points(rows, x_index, y_index):
        xs, ys = [], []
        valid = False
        for row in rows:
            x, y = row[x_index], row[y_index]
            for value in (x, y):
                if value is not None and (
                    isinstance(value, bool) or not isinstance(value, (int, float))
                ):
                    raise TypeError("plot columns must contain numbers or None")
            if x is None or y is None or not math.isfinite(x) or not math.isfinite(y):
                xs.append(None)
                ys.append(None)
            else:
                valid = True
                xs.append(x)
                ys.append(y)
        return xs, ys, valid

    def update(self, snapshot, x_index, y_indices):
        points = [self._points(snapshot.rows, x_index, i) for i in y_indices]
        any_valid = any(valid for _, _, valid in points)
        if not self.figure.data:
            if not any_valid:
                return 0
            self.figure.add_traces(
                [
                    self._go.Scatter(
                        name=label,
                        x=xs,
                        y=ys,
                        customdata=snapshot.sequences,
                        visible=valid,
                        connectgaps=False,
                        **self._style,
                    )
                    for label, (xs, ys, valid) in zip(self._series, points, strict=True)
                ]
            )
        else:
            with self.figure.batch_update():
                for trace, (xs, ys, valid) in zip(
                    self.figure.data, points, strict=True
                ):
                    trace.x, trace.y = xs, ys
                    trace.customdata = snapshot.sequences
                    if trace.visible != "legendonly":
                        trace.visible = valid
        return len(snapshot.rows) if any_valid else 0

    def configure(self, options):
        layout = {}
        style = {}
        for name in (
            "title",
            "xlabel",
            "ylabel",
            "xlim",
            "ylim",
            "grid",
            "line_color",
            "line_width",
            "marker_size",
            "mode",
        ):
            if name not in options:
                continue
            value = options[name]
            if name == "title":
                layout["title"] = {"text": value or ""}
            elif name in ("xlabel", "ylabel"):
                index = 0 if name == "xlabel" else 1
                layout[f"{'x' if index == 0 else 'y'}axis_title"] = (
                    self._labels[index] if value is None else value
                )
            elif name in ("xlim", "ylim"):
                axis = name[0] + "axis"
                layout[axis + "_range"] = value
                layout[axis + "_autorange"] = value is None
            elif name == "grid":
                layout.update(xaxis_showgrid=value, yaxis_showgrid=value)
            else:
                style[name] = value
        if style:
            self._validate_style(self._style | style)
        if layout:
            self._go.Layout(**layout)
        with self.figure.batch_update():
            if layout:
                self.figure.update_layout(**layout)
            if style:
                for trace in self.figure.data:
                    trace.update(**style)
                self._style.update(style)

    def close(self):
        self.figure.close()
