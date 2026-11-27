"""The Plotly implementation; no Plotly imports until construction."""

import math


class PlotlyBackend:
    def __init__(self, xlabel, ylabel):
        try:
            import anywidget  # noqa: F401 -- FigureWidget's optional dependency
            import plotly.graph_objects as go
        except ImportError as error:
            raise ImportError(
                "RealtimePlot requires plotlab[plotly]. Install the plotly extra."
            ) from error
        self._go = go
        self.figure = go.FigureWidget()
        self.figure.update_layout(
            template="plotly_white",
            uirevision="plotlab-keep-view",
            xaxis_title=xlabel,
            yaxis_title=ylabel,
        )
        self._labels = (xlabel, ylabel)
        self._line = {"width": 2}

    def update(self, snapshot, x_index, y_index):
        xs, ys = [], []
        valid = 0
        for row in snapshot.rows:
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
                valid += 1
                xs.append(x)
                ys.append(y)
        if not valid:
            if self.figure.data:
                self.figure.data[0].visible = False
            return 0
        if not self.figure.data:
            # Never construct an empty trace, including before the first sample.
            self.figure.add_trace(
                self._go.Scatter(
                    x=xs,
                    y=ys,
                    customdata=snapshot.sequences,
                    mode="lines",
                    connectgaps=False,
                    line=self._line,
                )
            )
        else:
            with self.figure.batch_update():
                trace = self.figure.data[0]
                trace.x, trace.y = xs, ys
                trace.customdata = snapshot.sequences
                trace.visible = True
        return len(snapshot.rows)

    def configure(self, options):
        layout = {}
        for name in (
            "title",
            "xlabel",
            "ylabel",
            "xlim",
            "ylim",
            "grid",
            "line_color",
            "line_width",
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
                self._line["color" if name == "line_color" else "width"] = value
        with self.figure.batch_update():
            if layout:
                self.figure.update_layout(**layout)
            if self.figure.data and any(k.startswith("line_") for k in options):
                self.figure.data[0].line.update(self._line)

    def close(self):
        self.figure.close()
