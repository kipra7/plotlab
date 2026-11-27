import marimo

__generated_with = "0.25.2"
app = marimo.App(width="full")


@app.cell
def _():
    import marimo as mo
    from measurement_panel_support import DemoPanel

    return DemoPanel, mo


@app.cell
def _(mo):
    mo.md("""
    # 測定パネル：2つのグラフ＋最新値＋記録状態
    模擬測定は約100 Hz、画面は2 Hzで更新します。「測定開始」を押してください。
    「グラフを固定」中も最新値・取得・CSV記録は継続します。
    「最新へ復帰」で取得済みの最新データを反映します。
    「測定停止を要求」は測定ループに終了を要求し、CSVを閉じます。
    """)


@app.cell
def _(DemoPanel, mo):
    panel = DemoPanel(mo.cli_args().get("csv-path", "panel_measurement.csv"))
    return (panel,)


@app.cell
def _(mo, panel):
    start_button = mo.ui.button(
        label="測定開始", on_click=lambda _: panel.start(thread_factory=mo.Thread)
    )
    stop_button = mo.ui.button(
        label="測定停止を要求", on_click=lambda _: panel.request_stop()
    )
    freeze_button = mo.ui.button(
        label="グラフを固定", on_click=lambda _: panel.freeze()
    )
    resume_button = mo.ui.button(label="最新へ復帰", on_click=lambda _: panel.resume())
    readout_view = mo.ui.anywidget(panel.readout)
    mo.vstack(
        [
            mo.hstack(
                [start_button, stop_button, freeze_button, resume_button],
                justify="start",
            ),
            readout_view,
            mo.hstack([panel.plots[0], panel.plots[1]], widths="equal"),
            mo.md("""
        初期値の「—」は未取得を表します。温度はグラフと数値の両方、電圧・電流は数値とI–V図で確認できます。
        CSVはカラム表示名・メタデータ付きで、開始ごとに時刻付きファイルを作成します。
        再開時は既存行も新しいCSVへ記録します。flushはOSへの書き出しで、電源断時の永続性保証ではありません。

        この画面はサンプルです。配置はMarimo、数値・状態表示はAnyWidget、図はRealtimePlotを使っています。
        """),
        ]
    )
    return freeze_button, readout_view, resume_button, start_button, stop_button


if __name__ == "__main__":
    app.run()
