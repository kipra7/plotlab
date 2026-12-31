# plotlab

[日本語ガイド｜仮想の電圧を2系列で表示し、CSVに保存する](docs/guide-ja.md)

測定結果を1行ずつ全件保持し、描画から独立してCSVに保存するライブラリです。
DatasetとCSV保存に加え、`from plotlab import RealtimePlot`でリアルタイム描画を利用できます。
既定は2 Hz・最新10,000行です。使い方は[RealtimePlot](docs/realtimeplot.md)を参照してください。
`plot.show()`で呼び出したセルに図を表示し、`plot.start()`で定期更新を開始します。

同じX軸に複数系列を重ねるには `RealtimePlot(data, x="time", y=["ch1", "ch2"], mode="lines+markers")`
を使います。Notebookの再実行時は `name="monitor"` を付けると同名の古い表示を閉じます。
`plotlab.stop_all()` で図と数値表示をまとめて停止し、`plotlab.close_all()` で破棄できます。
どちらも測定やCSV記録には影響しません。

Datasetの最新値を1列ずつ数値表示する`LatestValue`も利用できます。
`LatestValue(data, column="voltage", format=".4f")`で作成し、`show()`と`start()`で表示・更新します。
Plotly不要の`plotlab[widgets]`で利用できます。[使い方とデモ](docs/latestvalue.md)を参照してください。

```python
from plotlab import Dataset

data = Dataset(
    columns={"voltage": "Voltage (V)", "current": "Current (A)"},
    metadata={"measurement": "IV", "sample": "sampleA", "temperature_K": 300},
)
print(data.columns())  # ('voltage', 'current')
print(data.columns(labels=True))  # ('Voltage (V)', 'Current (A)')

filename = f"IV_{data.metadata['sample']}_T_{data.metadata['temperature_K']:g}K.csv"
with data.record_csv(filename, timestamp=True) as recording:
    print(recording.path)
    # この例では固定値。実際はユーザーの測定ループから追加する。
    data.append(voltage=0.1, current=0.001)
    data.append(voltage=0.2, current=0.002)

data.save_csv("IV_copy.csv")
```

- `append`は列の不足・余分なキー・配列などを拒否し、1行をまとめて追加します。
- `snapshot(after=0, limit=None)`は変更不可の`Snapshot`を返します。
  `columns`は列キー、`rows`は値のtuple、`sequences`は1から始まる行番号です。
  `after`より後の行から、`limit`指定時は最新N行だけを取得します。
- メタデータは`data.metadata["comment"] = "備考"`のように編集できます。
  ファイルには保存・記録開始時の内容を固定して残します。辞書の同時編集は非対応です。
- `save_csv`はその時点の全行、`record_csv`は開始時の全行と以後の追加行を保存します。
- UTF-8のCSVに`#`コメントでメタデータを残します。
  pandasでは`pd.read_csv(path, comment="#")`で表を読み取れます。
  `include_metadata=False`ならコメントを省略します。
- `timestamp=True`はファイル名にローカルの保存開始時刻を付加します。
  CSV内の時刻にはタイムゾーンも含めます。`timestamped_path(path)`は候補Pathだけを生成します。
- 既存ファイルは上書きしません。一括出力だけは`overwrite=True`で上書きを指定できます。
  保存先フォルダーは事前に作成してください。

一括保存は開始時の行数を固定し、分割して書き出します。出力中の追加行は次回の保存対象です。
`overwrite=True` は同じディレクトリの一時ファイルを閉じてから保存先を置換するため、
書き込み失敗時にも元ファイルを維持します。置換によりファイルの権限やハードリンクの関係が変わる場合があります。
同一PythonプロセスのPlotlabからは別Dataset経由でも記録・出力中のファイルを上書きできません。
別プロセスや外部アプリの操作は保護対象外です。

逐次記録は既定で毎行flushします。`with`からの正常終了・例外・KeyboardInterruptで
ファイルを閉じます。`flush_interval=1.0`などを指定すると、追加時に経過時間を確認して
まとめてflushします。タイマーは作らず、終了時と`recording.flush()`でも残りを出します。
同期書き込みなので、保存先が遅いと`append`も遅くなります。

**書き込みエラーが出た行はメモリに残ります。同じ行をappendし直さないでください。**
記録中は次の追加を拒否します。withを抜けた後、別名の`save_csv`で原本を保存できます。
カーネル強制終了時の書きかけ行や電源断までの保存は保証せず、fsyncは行いません。
全件をメモリにも保持するため、CSV記録中もメモリ使用量は増加します。

開発・検証:

```powershell
uv run pytest -q
$env:PLOTLAB_BROWSER_TESTS = "1"
uv run pytest -q
uv run marimo edit notebooks/streaming_demo.py
```

ブラウザ検証はWindowsではインストール済みEdgeを使用します。
ノートブックの「取得と同時にCSV記録」をオンにすると、計測開始ごとに新しいCSVを作ります。
再開時もそれまでの全行を含む別ファイルを作成します。
詳しい仕様は[設計文書](docs/step2-dataset-plan.md)、表示検証は[ノートブックの説明](notebooks/README.md)を参照してください。

AnyWidget / Plotlyによる2グラフ更新の検証も追加しています。
Marimo版とJupyterLabにセルごとにコピーする`.py`版の使い方は
[AnyWidget検証手順](notebooks/anywidget_README.md)を参照してください。
