# ruff: noqa: B018, PLR1711
import marimo

__generated_with = "0.25.2"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo
    from realtimeplot_jupyter import MockMeasurement

    from plotlab import RealtimePlot

    return MockMeasurement, RealtimePlot, mo


@app.cell
def _(mo):
    mo.md("""
    # RealtimePlot：公開APIの検証
    初期状態は線なし。図の表示後に開始してください。既定は2 Hz・最新10,000行。
    片方だけ停止しても測定とCSVは継続します。終了時は「測定終了」でCSVを閉じます。
    """)
    return


@app.cell
def _(MockMeasurement, RealtimePlot, mo):
    measurement = MockMeasurement(
        mo.cli_args().get("csv-path", "realtimeplot_measurement.csv")
    )
    plot1 = RealtimePlot(measurement.data, x="time", y="voltage")
    plot2 = RealtimePlot(measurement.data, x="voltage", y="current")
    return measurement, plot1, plot2


@app.cell
def _(plot1):
    plot1
    return


@app.cell
def _(plot2):
    plot2
    return


@app.cell
def _(mo):
    start = mo.ui.run_button(label="開始")
    finish = mo.ui.run_button(label="測定終了")
    mo.hstack([start, finish])
    return finish, start


@app.cell
def _(finish, measurement, mo, plot1, plot2, start):
    if finish.value:
        measurement.stop()
        plot1.stop()
        plot2.stop()
    elif start.value:
        plot1.start()
        plot2.start()
        measurement.start(thread_factory=mo.Thread)
    return


@app.cell
def _(mo):
    pause = mo.ui.run_button(label="1枚目を停止")
    resume = mo.ui.run_button(label="1枚目を再開")
    mo.hstack([pause, resume])
    return pause, resume


@app.cell
def _(pause, plot1, resume):
    if pause.value:
        plot1.stop()
    elif resume.value:
        plot1.start()
    return


@app.cell
def _(mo):
    tick = mo.ui.refresh(default_interval="1s")
    tick
    return (tick,)


@app.cell
def _(measurement, mo, plot1, plot2, tick):
    tick.value
    mo.md(
        f"図1: `{plot1.status()}`  \n図2: `{plot2.status()}`  \nCSV: `{measurement.saved_path}`  \n取得エラー: `{measurement.error}`"
    )
    return


if __name__ == "__main__":
    app.run()
