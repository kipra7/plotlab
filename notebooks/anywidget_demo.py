# ruff: noqa: B018, PLR1711
import marimo

__generated_with = "0.25.2"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo
    from anywidget_jupyter import WidgetDemo

    return WidgetDemo, mo


@app.cell
def _(mo):
    mo.md("""
    # AnyWidget / Plotly：2グラフの更新

    目標100 Hz取得・5 Hz描画。同じDatasetから2枚の独立したFigureWidgetを更新します。
    グラフが表示されてから開始してください。ズーム・パンも試せます。
    各図のタイトルのsample番号はブラウザへの反映確認用です。
    CSVは開始ごとに時刻付きで新規作成し、停止時に閉じます。
    診断の更新タイマーは取得・描画から独立しています。
    """)
    return


@app.cell
def _(WidgetDemo, mo):
    widget_demo = WidgetDemo(
        csv_path=mo.cli_args().get("csv-path", "anywidget_measurement.csv")
    )
    return (widget_demo,)


@app.cell
def _(mo, widget_demo):
    first_view = mo.ui.anywidget(widget_demo.figures[0])
    second_view = mo.ui.anywidget(widget_demo.figures[1])
    mo.vstack([first_view, second_view])
    return first_view, second_view


@app.cell
def _(mo):
    start = mo.ui.run_button(label="取得開始")
    stop = mo.ui.run_button(label="取得停止")
    first_enabled = mo.ui.switch(value=True, label="1枚目を更新")
    second_enabled = mo.ui.switch(value=True, label="2枚目を更新")
    mo.hstack([start, stop, first_enabled, second_enabled])
    return first_enabled, second_enabled, start, stop


@app.cell
def _(mo, start, stop, widget_demo):
    if stop.value:
        widget_demo.stop()
    elif start.value:
        widget_demo.start(thread_factory=mo.Thread)
    return


@app.cell
def _(first_enabled, second_enabled, widget_demo):
    widget_demo.set_enabled(0, first_enabled.value)
    widget_demo.set_enabled(1, second_enabled.value)
    return


@app.cell
def _(mo):
    diagnostic_tick = mo.ui.refresh(options=["1s"], label="診断表示だけを更新")
    diagnostic_once = mo.ui.run_button(label="診断を1回更新")
    mo.hstack([diagnostic_tick, diagnostic_once])
    return diagnostic_once, diagnostic_tick


@app.cell
def _(diagnostic_once, diagnostic_tick, mo, widget_demo):
    diagnostic_once.value
    diagnostic_tick.value
    _s = widget_demo.status()
    mo.md(
        f"取得数: **{_s['samples']}** / 動作中: **{_s['running']}**  \n"
        f"Python側の送信番号: {_s['sent']}  \n"
        f"CSV: `{_s['csv']}`  \nエラー: {_s['errors']}\n\n"
        "図のタイトルの番号と比較してください。送信番号は描画完了を保証しません。"
    )
    return


if __name__ == "__main__":
    app.run()
