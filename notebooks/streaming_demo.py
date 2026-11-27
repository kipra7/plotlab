# Marimoのセル末尾の表示式とreturnはノートブック形式の一部。
# ruff: noqa: B018, PLR1711

import marimo

__generated_with = "0.25.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import asyncio
    import math
    import random
    import threading
    import time
    from collections import deque

    import holoviews as hv
    import marimo as mo
    import pandas as pd
    import panel as pn
    from bokeh.models import CustomJS, Div

    pn.config.inline = True
    hv.extension("bokeh")
    return CustomJS, Div, asyncio, deque, hv, math, mo, pd, pn, random, threading, time


@app.cell
def _(mo):
    mo.md(r"""
    # リアルタイム表示方式の比較

    **100 Hzを目標に模擬計測**し、同じデータを次の2方式で表示します。

    - **HoloViews streaming**: `Buffer.send()` → `DynamicMap`で既存の図を更新。
    - **Marimo refresh**: `mo.ui.refresh`でセルを再実行し、履歴全体から図を再生成。

    どちらもHoloViews / Bokehで描画し、取得処理は描画と別のスレッドで動かします。
    「計測中」をオンにすると開始、オフにすると停止します。停止後も結果は残ります。
    **診断表示の更新は取得・描画とは独立**です。診断表示を止めても計測は続きます。
    **比較方式・描画頻度・表示期間を変えると、データと統計をリセットします。**

    起動: `uv run marimo edit notebooks/streaming_demo.py`
    （エディタのセル変更時の実行設定は `autorun` にしてください。）
    VS Code内で表示できない場合も、上記コマンドで通常のブラウザと比較できます。
    """)
    return


@app.cell
def _(mo):
    method = mo.ui.dropdown(
        options={
            "両方を比較": "both",
            "HoloViewsのみ": "stream",
            "Marimo refreshのみ": "refresh",
            "取得のみ（描画しない）": "acquisition",
        },
        value="両方を比較",
        label="比較方式",
    )
    draw_hz = mo.ui.slider(steps=[1, 2, 5, 10, 20], value=5, label="描画頻度 [Hz]")
    window = mo.ui.slider(steps=[2, 5, 10, 30, 60], value=10, label="表示期間 [s]")
    running = mo.ui.switch(value=False, label="計測中")
    mo.vstack([method, mo.hstack([draw_hz, window]), running])
    return draw_hz, method, running, window


@app.cell
def _(mo):
    auto_diagnostics = mo.ui.switch(value=True, label="診断表示を自動更新")
    capture_diagnostics = mo.ui.button(
        value=0,
        on_click=lambda value: value + 1,
        label="診断を1回更新",
    )
    observe_acquisition = mo.ui.run_button(label="1秒間の取得を確認")
    rebuild_stream = mo.ui.button(
        value=0, on_click=lambda value: value + 1, label="streaming表示を再構築"
    )
    mo.vstack(
        [
            mo.md("### 取得の確認（描画タイマーは不要）"),
            mo.hstack([auto_diagnostics, capture_diagnostics, observe_acquisition]),
            mo.md(
                "自動更新をオフにしたまま、手動更新や1秒間の観測で取得が続くか確認できます。"
            ),
        ]
    )
    return auto_diagnostics, capture_diagnostics, observe_acquisition, rebuild_stream


@app.cell
def acquisition_model(deque, math, random, threading, time):
    from contextlib import nullcontext as _nullcontext

    from plotlab import Dataset as _Dataset

    class DemoAcquisition:
        """Datasetに全件を記録し、描画には必要な範囲だけ渡す模擬計測。"""

        sample_hz = 100

        def __init__(self, capacity, csv_path=None):
            self.lock = threading.Lock()
            self.capacity = capacity
            self.dataset = _Dataset(
                {"time": "Time (s)", "value": "Signal"},
                metadata={"measurement": "streaming_demo"},
            )
            self.csv_path = csv_path
            self.saved_path = ""
            self.sample_times = deque(maxlen=self.sample_hz + 1)
            self.origin = time.perf_counter()
            self.count = 0
            self.injected = 0
            self.active = False
            self.missed = 0
            self.error = ""
            self.updates = {name: 0 for name in ("stream", "refresh")}
            self.costs = {name: deque(maxlen=100) for name in self.updates}
            self.skipped = 0

        def collect(self, should_exit):
            with self.lock:
                self.active = True
            try:
                with (
                    self.dataset.record_csv(self.csv_path, timestamp=True)
                    if self.csv_path
                    else _nullcontext()
                ) as recording:
                    if recording is not None:
                        self.saved_path = str(recording.path)
                    self._collect(should_exit)
            finally:
                with self.lock:
                    self.active = False

        def _collect(self, should_exit):
            rng = random.Random(0)
            period = 1 / self.sample_hz
            deadline = time.perf_counter()
            with self.lock:
                self.sample_times.clear()
            while not should_exit():
                now = time.perf_counter()
                if now < deadline:
                    time.sleep(min(deadline - now, 0.02))
                    continue
                # 遅れたサンプルを後から捏造・連続生成しない。
                missed = int((now - deadline) / period)
                deadline += (missed + 1) * period
                elapsed = now - self.origin
                value = math.sin(2 * math.pi * elapsed) + rng.gauss(0, 0.08)
                with self.lock:
                    self.dataset.append(time=elapsed, value=value)
                    self.count += 1
                    self.missed += missed
                    self.sample_times.append(now)

        def inject_test_signal(self):
            """停止中の描画テスト用。計測で取得した点数とは別に数える。"""
            with self.lock:
                if self.active:
                    raise RuntimeError("計測を停止してから固定信号を投入してください。")
                last = self.dataset.snapshot(limit=1).rows
                start = last[-1][0] + 0.01 if last else 0.0
                for index in range(100):
                    self.dataset.append(
                        time=start + index / 100,
                        value=math.sin(2 * math.pi * index / 100),
                    )
                    self.count += 1
                self.injected += 100

        def snapshot(self, after=0):
            # コピー以外の変換・描画はロックの外で行う。
            snapshot = self.dataset.snapshot(after=after, limit=self.capacity)
            return [
                (sequence, *row)
                for sequence, row in zip(snapshot.sequences, snapshot.rows, strict=True)
            ]

        def record_update(self, method, started, skipped=0):
            duration = (time.perf_counter() - started) * 1000
            with self.lock:
                self.updates[method] += 1
                self.costs[method].append(duration)
                self.skipped += skipped

        def fail(self, error):
            with self.lock:
                self.error = f"{type(error).__name__}: {error}"

        def statistics(self):
            with self.lock:
                times = list(self.sample_times)
                rate = (
                    (len(times) - 1) / (times[-1] - times[0]) if len(times) > 1 else 0
                )
                rows = []
                for name, title in (
                    ("stream", "HoloViews streaming"),
                    ("refresh", "Marimo refresh"),
                ):
                    costs = self.costs[name]
                    rows.append(
                        {
                            "方式": title,
                            "更新回数": self.updates[name],
                            "平均 [ms]": round(sum(costs) / len(costs), 2)
                            if costs
                            else None,
                            "最大 [ms]": round(max(costs), 2) if costs else None,
                        }
                    )
                return {
                    "rate": rate,
                    "count": self.count,
                    "measured": self.count - self.injected,
                    "injected": self.injected,
                    "active": self.active,
                    "retained": min(len(self.dataset), self.capacity),
                    "total": len(self.dataset),
                    "saved_path": self.saved_path,
                    "missed": self.missed,
                    "skipped": self.skipped,
                    "error": self.error,
                    "rows": rows,
                }

    return (DemoAcquisition,)


@app.cell
def _(mo):
    csv_enabled = mo.ui.switch(value=False, label="取得と同時にCSV記録")
    csv_filename = mo.ui.text(
        value="measurement.csv", label="CSVファイル名（時刻を自動付加）"
    )
    mo.vstack(
        [
            csv_enabled,
            csv_filename,
            mo.md(
                "設定変更で原本もリセットします。記録をオンにすると計測開始ごとに新しいCSVへ全件を記録します。停止時にファイルを閉じます。"
            ),
        ]
    )
    return csv_enabled, csv_filename


@app.cell
def _(DemoAcquisition, csv_enabled, csv_filename, draw_hz, method, window):
    mode = method.value
    update_interval = 1 / draw_hz.value
    capacity = window.value * DemoAcquisition.sample_hz
    acquisition = DemoAcquisition(
        capacity, csv_filename.value if csv_enabled.value else None
    )
    return acquisition, capacity, mode, update_interval


@app.cell
def _(acquisition, mo, running):
    if running.value:

        def _collect():
            _thread = mo.current_thread()
            try:
                acquisition.collect(lambda: _thread.should_exit)
            except Exception as _error:  # noqa: BLE001 -- スレッドの例外を統計欄に表示する
                acquisition.fail(_error)

        # セルの再実行・削除時は should_exit を確認して終了する。
        mo.Thread(target=_collect, daemon=True, name="plotlab-demo-acquisition").start()
    return


@app.cell
def _(
    CustomJS,
    Div,
    acquisition,
    capacity,
    hv,
    mo,
    mode,
    pd,
    pn,
    rebuild_stream,
    threading,
    time,
):
    # acquisitionへの依存により、設定変更時にストリームも作り直す。
    acquisition
    rebuild_stream.value
    stream_models = {}
    _send_lock = threading.Lock()
    _cursor = [0]
    if mode in ("both", "stream"):
        _initial_rows = acquisition.snapshot()
        _initial_frame = pd.DataFrame(
            _initial_rows, columns=["sequence", "time", "value"]
        ).astype({"sequence": "int64", "time": float, "value": float})
        _cursor[0] = _initial_rows[-1][0] if _initial_rows else 0
        stream_buffer = hv.streams.Buffer(
            _initial_frame[["time", "value", "sequence"]],
            length=capacity,
            index=False,
        )
        _receipt = Div(
            text=(
                f"初期表示: 最終サンプル #{_cursor[0]} / 追加更新は未受信"
                if _initial_rows
                else "ブラウザ受信: まだデータ更新を受信していません"
            ),
            width=650,
            height=35,
            syncable=False,
            name="plotlab_stream_receipt",
        )

        def _attach_receipt(plot, element):
            source = plot.handles["source"]
            if stream_models.get("source") is source:
                return
            stream_models["source"] = source
            callback = CustomJS(
                args={"source": source, "receipt": _receipt},
                code="""
                const seq = source.data.sequence ?? [];
                const last = seq.length ? seq[seq.length - 1] : 0;
                receipt.text = `ブラウザ受信: 最終サンプル #${last} / ${seq.length}点`;
            """,
            )
            for event in ("data", "streaming", "patching"):
                source.js_on_change(event, callback)

        _plot = hv.DynamicMap(
            lambda data: hv.Curve(data, "time", ["value", "sequence"]),
            streams=[stream_buffer],
        ).opts(
            height=260,
            width=650,
            ylim=(-1.5, 1.5),
            tools=["hover"],
            hooks=[_attach_receipt],
            xlabel="経過時間 [s]",
            ylabel="模擬信号",
            title="HoloViews streaming",
        )
        # 明示的なPanel連携で、静的HTMLへのフォールバックを避ける。
        stream_view = mo.ui.panel(pn.Column(_plot, _receipt))

        def push_stream():
            # 手動送信とバックグラウンド送信のカーソルを共通にする。
            with _send_lock:
                started = time.perf_counter()
                rows = acquisition.snapshot(after=_cursor[0])
                if rows:
                    frame = pd.DataFrame(rows, columns=["sequence", "time", "value"])
                    stream_buffer.send(frame[["time", "value", "sequence"]])
                    acquisition.record_update(
                        "stream", started, skipped=rows[0][0] - _cursor[0] - 1
                    )
                    _cursor[0] = rows[-1][0]
    else:
        stream_buffer = None
        push_stream = None
        stream_view = mo.md("HoloViews streamingは比較対象外です。")
    stream_view
    return push_stream, stream_buffer, stream_models, stream_view


@app.cell
def _(acquisition, mo, push_stream, stream_view, time, update_interval):
    # 表示先を構築してから送信スレッドを起動する。このセルはrefreshで再実行しない。
    stream_view
    if push_stream is not None:

        def _push_stream():
            _thread = mo.current_thread()
            _deadline = time.perf_counter()
            try:
                while not _thread.should_exit:
                    _now = time.perf_counter()
                    if _now < _deadline:
                        time.sleep(min(_deadline - _now, 0.05))
                        continue
                    push_stream()
                    # 描画が遅い場合も追いつくための過剰な再描画はしない。
                    _deadline = max(_deadline + update_interval, time.perf_counter())
            except Exception as _error:  # noqa: BLE001 -- スレッドの例外を統計欄に表示する
                acquisition.fail(_error)

        mo.Thread(target=_push_stream, daemon=True, name="plotlab-demo-stream").start()
    return


@app.cell
def _(mo, rebuild_stream, running):
    fixed_signal = mo.ui.run_button(label="固定信号100点を投入", disabled=running.value)
    mo.vstack(
        [
            mo.md("### 描画の確認（計測を止めた状態で試す）"),
            fixed_signal,
            rebuild_stream,
            mo.md(
                "グラフと、その直下の「ブラウザ受信」が表示されてから押してください。"
                "既知の正弦波を投入し、streamingでは既存の図へ送り、refreshでは図を再生成します。"
                "反映されない場合は、保持済みデータからstreaming表示を再構築できます（計測データは消えません）。"
            ),
        ]
    )
    return (fixed_signal,)


@app.cell
def _(acquisition, fixed_signal, push_stream):
    fixed_data_revision = 0
    if fixed_signal.value:
        acquisition.inject_test_signal()
        if push_stream is not None:
            push_stream()
        fixed_data_revision = acquisition.statistics()["count"]
    return (fixed_data_revision,)


@app.cell
async def _(acquisition, asyncio, mo, observe_acquisition):
    mo.stop(not observe_acquisition.value)
    _before = acquisition.statistics()["measured"]
    await asyncio.sleep(1)
    _after = acquisition.statistics()["measured"]
    mo.md(
        f"**1秒観測: 取得数 {_before} → {_after}（+{_after - _before}点）**  \n"
        "この観測には診断表示・描画のタイマーを使っていません。"
    )
    return


@app.cell
def _(mo, mode, running, update_interval):
    refresh = mo.ui.refresh(
        options=[update_interval],
        default_interval=(
            update_interval if running.value and mode in ("both", "refresh") else None
        ),
        label="Marimo描画タイマー",
    )
    refresh if mode in ("both", "refresh") else mo.md(
        "Marimo描画タイマーは停止中です。"
    )
    return (refresh,)


@app.cell
def _(acquisition, fixed_data_revision, hv, mo, mode, pd, refresh, time):
    refresh.value
    fixed_data_revision
    if mode in ("both", "refresh"):
        _started = time.perf_counter()
        _rows = acquisition.snapshot()
        _frame = pd.DataFrame(_rows, columns=["sequence", "time", "value"])
        _plot = hv.Curve(_frame, "time", "value").opts(
            height=260,
            width=650,
            ylim=(-1.5, 1.5),
            xlabel="経過時間 [s]",
            ylabel="模擬信号",
            title="Marimo refresh",
        )
        _view = mo.ui.panel(_plot)
        if _rows:
            acquisition.record_update("refresh", _started)
    else:
        _view = mo.md("Marimo refreshは比較対象外です。")
    _view
    return


@app.cell
def _(
    acquisition,
    auto_diagnostics,
    capture_diagnostics,
    mo,
    mode,
    stream_buffer,
    stream_models,
    time,
):
    capture_diagnostics.value

    def _diagnostics():
        stats = acquisition.statistics()
        source = stream_models.get("source")
        model_seq = list(source.data.get("sequence", [])) if source is not None else []
        buffered = (
            list(stream_buffer.data["sequence"]) if stream_buffer is not None else []
        )
        rows = [
            row
            for row in stats["rows"]
            if mode == "both"
            or row["方式"]
            == (
                "HoloViews streaming"
                if mode == "stream"
                else "Marimo refresh"
                if mode == "refresh"
                else ""
            )
        ]
        table = "| 方式 | Python更新回数 | 平均 ms | 最大 ms |\n|---|---:|---:|---:|\n"
        table += "\n".join(
            f"| {row['方式']} | {row['更新回数']} | {row['平均 [ms]']} | {row['最大 [ms]']} |"
            for row in rows
        )
        return mo.vstack(
            [
                mo.md(
                    f"### 診断スナップショット\n\n取得ワーカー: **{'動作中' if stats['active'] else '停止中'}** / "
                    f"取得数: **{stats['measured']}** / 固定信号: **{stats['injected']}点**  \n"
                    f"取得速度（直近最大101点）: **{stats['rate']:.1f} Hz** / 表示用点数: **{stats['retained']}** / 原本全件: **{stats['total']}**  \n"
                    f"取得の欠測スロット: **{stats['missed']}** / stream送信前の欠落: **{stats['skipped']}**"
                ),
                mo.md(
                    f"| 確認段階 | 最終サンプル番号 |\n|---|---:|\n"
                    f"| データ保持 | {stats['count']} |\n"
                    f"| HoloViews Buffer | {buffered[-1] if buffered else 0} |\n"
                    f"| Python側 Bokehモデル | {model_seq[-1] if model_seq else 0} |\n\n"
                    "ブラウザ側の受信は、グラフ直下の「ブラウザ受信」で確認します。"
                ),
                mo.md(table)
                if rows
                else mo.md("取得のみのため、描画更新はありません。"),
                mo.md(
                    f"CSV記録先: `{stats['saved_path']}`"
                    if stats["saved_path"]
                    else "CSV記録はオフ、または未開始です。"
                ),
                mo.callout(stats["error"], kind="danger")
                if stats["error"]
                else mo.md(""),
            ]
        )

    mo.output.replace(_diagnostics())
    if auto_diagnostics.value:

        def _watch_diagnostics():
            thread = mo.current_thread()
            while not thread.should_exit:
                time.sleep(0.5)
                if not thread.should_exit:
                    mo.output.replace(_diagnostics())

        mo.Thread(
            target=_watch_diagnostics, daemon=True, name="plotlab-demo-diagnostics"
        ).start()
    return


@app.cell
def _(mo):
    mo.md(r"""
    ### 検証の進め方と指標の範囲

    1. **計測を停止した状態**で「固定信号100点を投入」を押す。
       グラフの初期表示を待ってから押してください。両方に正弦波が現れ、
       streaming直下の「ブラウザ受信」が初回なら #100 になるか確認する。
       Python側の番号だけが増え、受信番号が増えなければ、画面との通信・反映の問題です。
       初期化前に送った更新は反映されないことがあります。「streaming表示を再構築」で
       現在のデータが表示されるかも確認します。この操作は差分更新とは別の検証です。
    2. **取得のみ**を選び、「診断表示を自動更新」をオフにして計測を開始する。
       「1秒間の取得を確認」で点数が増えれば、描画・診断から独立して取得できています。
       「診断を1回更新」は、その時点の状態を読むだけです。
    3. **HoloViewsのみ**で計測を開始し、診断表示を止めても「ブラウザ受信」が進むか確認する。
       受信番号はブラウザ側のJavaScriptだけが更新し、Pythonから値を書き込みません。
       受信を確認できても、キャンバスへの描画完了を測定したことにはなりません。
    4. **Marimo refreshのみ**も試し、同じ信号が流れ、停止・再開できることを確認する。
    5. 描画頻度を1 → 5 → 20 Hz、表示期間を2 → 10 → 60秒に変え、
       取得速度・欠測・更新処理時間・操作のしやすさを比較する。
       両方表示すると、両方式の負荷が計測に影響します。

    検証済みの環境情報は `uv run marimo --version` と `uv tree` で確認できます。
    VS Code内でだけ失敗する場合は、通常のブラウザで同じ手順を試してください。

    更新処理時間は直近100更新のPython側の平均・最大です。
    streamingは差分取得・DataFrame変換・`Buffer.send()`、refreshは履歴取得から
    図とPanel表示オブジェクトの再生成までを測ります。
    **Marimo側の送信待ち・ブラウザでの描画完了時間は含みません。**
    初回表示のコストはstreaming側の統計に含まれません。
    停止するとrefreshの自動更新も停止します（手動更新は可能です）。
    streamingは残りのデータを反映してから待機します。
    取得速度は停止直前の値を保持し、再開時に集計を始め直します。

    表示期間は100 Hz換算の保持点数です。スレッドのスケジューリングや
    PythonのGILによる遅延はあり、100 Hzの厳密な保証はありません。
    欠測スロットは予定時刻から1周期以上遅れ、取得を省略した回数です。
    Datasetには全件を保持し、描画に渡す範囲だけを制限します。
    stream側の欠落数は表示更新から外れた点数で、原本やCSVからの欠落ではありません。
    ズーム・パンが更新時に保持されるか、表示のちらつきがないかは画面上で確認してください。

    参照: [HoloViews streaming](https://holoviews.org/user_guide/Streaming_Data.html)、
    [Marimo refresh](https://docs.marimo.io/api/inputs/refresh/)、
    [Marimo threads](https://docs.marimo.io/api/control_flow/#marimo.Thread)。
    """)
    return


if __name__ == "__main__":
    app.run()
