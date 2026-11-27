# ruff: noqa: PLR1711
import marimo

__generated_with = "0.25.2"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo

    from plotlab import Dataset, LatestValue

    return Dataset, LatestValue, mo


@app.cell
def _(mo):
    mo.md("""
    # LatestValue：1列ずつ最新値を表示
    「更新開始」→「サンプルを追加」の順に操作してください。数値表示は2 Hzで更新します。
    電圧表示だけを停止しても、Datasetへの追加と他の表示の更新は続けられます。
    Widget自体には操作ボタンを含めず、ここでは検証用にMarimoのボタンを配置しています。
    """)
    return


@app.cell
def _(Dataset, LatestValue):
    data = Dataset(
        {
            "voltage": "Voltage (V)",
            "current": "Current (A)",
            "temperature": "Temperature (K)",
        }
    )
    voltage = LatestValue(data, column="voltage", format=".4f")
    current = LatestValue(data, column="current", format=".6f")
    temperature = LatestValue(data, column="temperature", format=".3f")
    readouts = (voltage, current, temperature)
    return current, data, readouts, temperature, voltage


@app.cell
def _(readouts):
    for _value in readouts:
        _value.show()
    return


@app.cell
def _(data, mo, voltage):
    def _append(_):
        count = len(data) + 1
        data.append(
            voltage=count / 10, current=count / 1000, temperature=300 + count / 100
        )

    append_sample = mo.ui.button(label="サンプルを追加", on_click=_append)
    pause_voltage = mo.ui.button(
        label="電圧表示だけ停止", on_click=lambda _: voltage.stop()
    )
    resume_voltage = mo.ui.button(
        label="電圧表示を再開", on_click=lambda _: voltage.start()
    )
    start_updates = mo.ui.run_button(label="更新開始")
    stop_updates = mo.ui.run_button(label="全表示を停止")
    mo.vstack(
        [
            mo.hstack([start_updates, stop_updates, append_sample], justify="start"),
            mo.hstack([pause_voltage, resume_voltage], justify="start"),
        ]
    )
    return append_sample, pause_voltage, resume_voltage, start_updates, stop_updates


@app.cell
def _(readouts, start_updates):
    if start_updates.value:
        for _value in readouts:
            _value.start()
    return


@app.cell
def _(readouts, stop_updates):
    if stop_updates.value:
        for _value in readouts:
            _value.stop()
    return


if __name__ == "__main__":
    app.run()
