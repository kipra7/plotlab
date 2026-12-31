# RealtimePlot

同じX列を使う1系列または複数系列を、線・点・線と点で表示します。既定は2 Hz、最新10,000行です。
Datasetが全件を保持し、RealtimePlotはその表示だけを担当します。

## インストールと表示

描画用の追加依存は`plotlab[plotly]`として定義しています。
このリポジトリで実行する場合は`uv sync --extra plotly`を使います。
Dataset単独ではPlotlyもMarimoも必要ありません。図の生成時にPlotly／AnyWidgetを読み込みます。

最初のセル:

```python
from plotlab import Dataset, RealtimePlot

data = Dataset({"voltage": "Voltage (V)", "current": "Current (A)"})
plot = RealtimePlot(data, x="voltage", y="current")
plot.show()  # このセルの出力欄へ表示
```

表示後に`plot.start()`を実行します。同じセルに続けて書くことも、別セルで開始することもできます。
以後、測定コードが`data.append(voltage=..., current=...)`で追加すると定期反映します。
MarimoとJupyterで同じ書き方です。`show()`はセルの最後でなくても、関数やループの中でも表示できます。
既存の出力は残して図を追加し、戻り値はNoneです。更新ワーカーは起動しません。
従来どおりセル末尾に`plot`を置く方法と、Jupyterの`display(plot)`も利用できます。

```python
plot.show()
plot.start()
print("描画を開始しました")  # show()が最後の式でなくても図を表示
```
データ到着前は線のない図を表示し、最初の実データから線を追加します。架空の点は作りません。

| API | 動作 |
| --- | --- |
| `show()` | 呼び出したセルの出力欄に図を表示。定期更新の開始は別途start() |
| `start()` | 更新開始。既に動作中なら何もしない |
| `update()` | 最新データを1回反映。定期更新なしでも使用可能 |
| `stop()` | ワーカーを待って停止し、最新データを1回反映。再開可能 |
| `close()` | 停止してWidgetを破棄。再利用不可。繰り返し呼び出し可能 |
| `configure(...)` | 指定項目だけ変更 |
| `status()` | 動作・閉鎖状態、全行数、表示点数、最終反映行番号、直近のPython描画エラー、更新設定を返す |
| `figure` | バックエンド固有の図。初版はPlotly FigureWidget |

操作メソッドはNoneを返します。`stop()`は取得やCSV記録を止めません。
測定終了時には**取得を止めてから**`plot.stop()`を呼ぶと、最終行まで反映できます。
CSVは従来どおり`with data.record_csv(...)`で管理してください。
複数の図は同じDatasetを渡して個別に作成します。

## 複数系列とマーカー

```python
from plotlab import Dataset, RealtimePlot

data = Dataset({"t": "Time (s)", "a": "CH1 (V)", "b": "CH2 (V)"})
plot = RealtimePlot(data, x="t", y=["a", "b"], mode="lines+markers",
                    marker_size=7, name="voltage-monitor")
plot.configure(ylabel="Voltage (V)")
plot.show()
plot.start()
data.append(t=0, a=0.012, b=0.011)
data.append(t=1, a=0.013, b=None)
data.append(t=2, a=0.014, b=0.012)
```

`y` は従来の文字列、または重複のない列キーのリスト・タプルです。
全系列が同じY軸を使います。凡例には各列の表示名が出ます。
欠測は系列ごとに処理し、Xが欠測の行は全系列で欠測になります。
表示点数は窓の行数で、系列数を掛けません。全系列が全欠測なら0です。

`mode` は `"lines"`（既定）、`"markers"`、`"lines+markers"` から選べます。
最初の1点や孤立点を見たい場合はマーカーを使います。
`plot.configure(mode="markers", marker_size=5)` で全系列を一括変更できます。
マーカーサイズの既定は6です。色はPlotlyが系列別に割り当てます。
`line_color` を指定すると各系列の線色を同じ色に設定します。
色やサイズはデータ到着前にも検証します。

## Notebookでの再実行

`name` は任意です。指定すると同じPythonプロセス内で同じ名前の
RealtimePlotまたはLatestValueを作り直す際に、古い表示の更新を停止してWidgetを閉じます。
別々に残す図には別名を使ってください。名前を省略すると自動置換しません。

`plotlab.stop_all()` はすべての図と数値表示を停止し、最終更新を行います。
再開は各表示の `start()` で行います。`plotlab.close_all()` は一括で破棄します。
いずれも計測処理やCSV記録は継続します。一部が失敗しても残りの表示を処理してから
`ExceptionGroup` で報告します。

## 設定

```python
plot.configure(title="I–V", xlim=(-1, 1), ylim=None, grid=True,
               line_color="#1565C0", line_width=2,
               refresh_hz=2, max_points=10000)
```

`title`、`xlabel`、`ylabel`、`xlim`、`ylim`、`grid`、`line_color`、`line_width`と
更新頻度・表示行数を変更できます。軸ラベルのNoneはDatasetの表示名、軸範囲のNoneは自動範囲に戻します。
初期状態はタイトルなし、自動軸、グリッドあり、線幅2、Plotlyの白背景です。
`backend="plotly"`のみ対応しています。

細かい見た目は停止中に`plot.figure.update_layout(template="simple_white", height=400)`などで変更します。
通常のデータ更新はスタイルやユーザーのズーム・パンを上書きしません。
管理対象の線の削除・追加、x/y・UIDの直接変更はサポートしません。

数値列を対象とし、None・NaN・無限大は欠測として線を途切れさせます。全欠測の窓では線を隠します。
文字列やboolは描画エラーです。DatasetとCSVの値は変更しません。
表示点数は欠測の行も含む表示窓の行数で、全欠測時は0です。

## 終了とエラー

Python側の更新処理が失敗するとワーカーを停止し、警告と`status()['last_error']`に記録します。
手動の更新・設定エラーは呼び出し元へ返します。修正後の更新成功で描画エラーを解除します。
Widgetのブラウザ側・通信コールバックのエラーはノートブックの出力にも確認してください。
それらすべてを`last_error`で検出する機構ではありません。

Marimoでは開始セルの無効化・再実行時の停止要求を検知します。
Jupyterで名前を省略した場合は、インスタンスを置き換える前に古い`plot.close()`を呼びます。
停止を5秒待ってもワーカーが終了しない場合はTimeoutErrorを返し、重複ワーカーを起動しません。

## デモと検証

```powershell
uv run marimo edit notebooks/realtimeplot_demo.py
uv run jupyter lab
```

Jupyterでは`notebooks/realtimeplot_jupyter.py`の5ブロックを別セルにコピーします。
全セル一括実行をすると開始直後に停止まで実行されるので、操作ごとに実行してください。
両デモは100 Hzを目標にした模擬取得と時刻付きCSV記録を別のワーカーで行います。
実際の周期はOS・保存先などに依存し、2 Hz描画も厳密な周期保証ではありません。
ブラウザが遅い場合に完了通知で送信量を調整する仕組みは初版には含みません。

VS Code Jupyterでも「線なしの初期表示→取得開始→最初の実測点→2図更新→片方停止→再開→測定終了」を確認してください。
ズーム・再表示も試し、セル出力の`KeyError: 'uid'`を含む例外の有無を確認します。
初版についてはユーザー環境での正常動作の報告を受けています。追加したshow()でも同じ操作を確認できます。

```powershell
uv run pytest -q
$env:PLOTLAB_BROWSER_TESTS = "1"
uv run pytest -q
```

2026-10-23のWindows / Edge検証ではブラウザを含む39件が通過しました。
公開APIの2図更新・独立停止・最終CSV行数、JupyterLabでのズーム保持・再表示、
Marimoでの開始セル再実行も確認しました。既存のasyncio非推奨警告は4件あります。
Ruff、Marimoのstrictチェック、wheelビルド、Plotlyなしの独立環境でのDataset利用も確認済みです。
初版については、ユーザー環境のVS Code Jupyterでも動作したとの報告を受けています。
追加した`show()`はMarimo・JupyterLabの実ブラウザで検証済みです。
