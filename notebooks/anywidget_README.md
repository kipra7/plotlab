# AnyWidget / Plotlyの検証

同じDatasetから、時間–電圧と電圧–電流を2つの独立したFigureWidgetに表示します。
目標100 Hzで取得し、5 Hzで直近2,000点を描画します。取得した全件はDatasetとCSVに残します。
これはバックエンドを選ぶための実験コードです。RealtimePlotの公開APIではありません。

VS Code Jupyterの`KeyError: 'uid'`を調べる場合は、
[UIDエラーの検証手順](../docs/anywidget-uid-investigation.md)と
`anywidget_uid_probe.py`を使ってください。
counterとseeded-oneだけを比較するコピー用コードは`anywidget_uid_compare.py`です。
環境共通の公開APIについては[RealtimePlot設計案](../docs/realtimeplot-design-notes.md)にまとめています。

依存関係は開発用に追加済みです。以下のコマンドはプロジェクトルートで実行します。

## Marimo

```powershell
uv sync
uv run marimo edit notebooks/anywidget_demo.py
```

2枚の空グラフが表示されてから「取得開始」を押してください。
「診断表示だけを更新」のタイマーは初期状態では停止しています。
タイマーを開始しなくても、図のタイトルの`sample #...`が増えていくことを確認できます。
診断を更新すると、全件の取得数、Python側の送信番号、CSVパス、ワーカーのエラーを確認できます。

CSVは作業ディレクトリに`anywidget_measurement_保存開始時刻.csv`として作成します。
別の名前や保存先を指定する場合（保存先フォルダーは作成済みにしてください）:

```powershell
uv run marimo edit notebooks/anywidget_demo.py -- --csv-path IV_T_300K.csv
```

既存の`streaming_demo.py`とは独立したノートブックです。

## JupyterLab：.pyをセルごとにコピー

```powershell
uv run jupyter lab
```

新規Pythonノートブックを作り、このプロジェクトの`.venv`を使うカーネルを選択します。
`anywidget_jupyter.py`の`# %%`で区切った5ブロックを、それぞれ別のセルへコピーしてください。
最初のブロックには`WidgetDemo`クラス全体を含めます。
ファイル全体を1セルに貼ったり「全セル実行」したりすると、開始直後に停止セルまで実行されます。

| セル | 実行するタイミングと内容 |
| --- | --- |
| 1 | 最初に実行。importとクラス定義のみ |
| 2 | インスタンス作成・2グラフ表示。`WidgetDemo(csv_path="IV_T_300K.csv")`のように名前を変更可能 |
| 3 | グラフ表示後に取得開始。繰り返しても取得中の二重起動を防ぐ |
| 4 | 測定中に1枚目だけ更新停止。`demo.set_enabled(0, True)`で再開 |
| 5 | 測定を終えるときに停止・CSVを閉じる。`demo.status()`で保存先を確認 |

セル2の再実行時は以前のインスタンスを停止・破棄してから置き換えます。
クラス定義を変更し直す場合も、古いインスタンスを停止してからセル2を実行してください。
`demo.close()`したインスタンスは再利用できません。
JupyterLabではセルの処理終了後もバックグラウンド取得が続くため、終了時はセル5を実行します。

## 共通の確認項目

| 操作 | 期待する動作 |
| --- | --- |
| 取得開始、数秒待つ | 2枚の線とタイトルのサンプル番号が増える |
| 1枚目の更新だけ停止 | 1枚目の番号が止まり、2枚目の番号とDataset/CSVの行数は増える |
| 1枚目を再開 | 保持していた全件のうち最新2,000点に追いつく |
| ズーム・パン | 続くデータ更新で操作した表示範囲がリセットされない |
| 取得停止 | ワーカーが停止し、CSVが閉じる。診断の取得数とCSVのデータ行数が一致する |
| 再開 | 同じDatasetを使い、過去の全行を含む別の時刻付きCSVを新規作成する |

各図は同一のスナップショットを参照しますが、ブラウザで2枚が同時に描画完了する保証はありません。
タイトルの番号はブラウザに適用されたデータの目印で、描画完了時刻の計測値ではありません。
更新は最新点の送信頻度と点数を制限する方式で、ブラウザの完了通知に応じた送信制御は実装していません。
遅いフロントエンドや長時間の測定では通信遅延も確認してください。

CSVは既定で毎行flushします。取得周期にはCSV書き込みの時間も含まれ、100 Hzを保証するものではありません。
強制終了や電源断で書きかけの行まで保証する方式ではなく、全件のメモリ保持による使用量増加もあります。

自動検証:

```powershell
uv run pytest -q
$env:PLOTLAB_BROWSER_TESTS = "1"
uv run pytest -q
```

ブラウザ検証はWindowsではEdgeを使います。MarimoとJupyterLabの実際の画面上で
2グラフ更新・片方の停止と再開・CSVを確認します。検証用のサーバーと子カーネルは終了時に停止します。
VS Code内の表示は、このブラウザ検証の対象には含みません。

使用しているAPIの参考: [Plotly FigureWidget](https://plotly.com/python/figurewidget/)、
[Marimo AnyWidget](https://docs.marimo.io/api/inputs/anywidget/)。
