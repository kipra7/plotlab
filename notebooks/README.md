# LatestValueのデモ

```powershell
uv run marimo edit notebooks/latestvalue_demo.py
```

独立した`plotlab.LatestValue`を列ごとに作成し、2 Hzで電圧・電流・温度を表示します。
「更新開始」後に「サンプルを追加」を押すと最新値に変わります。
「電圧表示だけ停止」「電圧表示を再開」で他の表示との独立性を確認できます。
JupyterLab用のコピー元は`latestvalue_jupyter.py`です。[公開API](../docs/latestvalue.md)も参照してください。

# 測定パネルのサンプル

```powershell
uv run marimo edit notebooks/measurement_panel_demo.py
```

約100 Hzの模擬測定をDatasetへ追加し、2 Hzで2つのグラフとAnyWidgetの
最新値・取得件数・CSV記録状態を更新します。配置とボタンはMarimoを使用します。
ライブラリAPIの追加前に操作感を確認するためのサンプルで、補助実装は
`measurement_panel_support.py`に分けています。追加の依存関係はありません。

1. 「測定開始」で取得とCSV記録を開始します。
2. 「グラフを固定」で2図だけを固定します。最新値・取得数・CSVは更新を続けます。
3. 「最新へ復帰」で最新の表示窓を反映し、追従を再開します。ズーム解除は図の操作で行います。
4. 「測定停止を要求」で測定ループを終了し、CSVを閉じます。「停止済み」を確認してください。

初期値は「—」。温度・電圧・電流の数値はDatasetの最新行を表示し、
グラフに選んでいない列も表示できます。カラム表示名と単位をそのまま使います。
CSVは実行時の作業ディレクトリに`panel_measurement_日時.csv`として保存します。
再開時は既存行も含めて別のCSVに記録します。各CSVの記録件数と取得件数は別に表示し、
記録エラーも画面に残します。毎行flushしますが電源断時の永続性保証はありません。
取得・表示ワーカーはmo.Threadで動かし、開始したセルの破棄・中断による終了要求にも対応します。
模擬測定のため100 Hzは目標値であり、厳密な周期は保証しません。

サンプル検証:

```powershell
uv run pytest -q tests/test_measurement_panel.py
$env:PLOTLAB_BROWSER_TESTS = "1"
uv run pytest -q tests/test_measurement_panel_browser.py
```

# streaming_demo.py の検証

公開APIを使う新しいデモは`realtimeplot_demo.py`（Marimo）と
`realtimeplot_jupyter.py`（Jupyterコピー用）です。[実行手順](../docs/realtimeplot.md)を参照してください。

AnyWidgetでの2グラフ同時更新とJupyterLab向けのコピー用コードは
[AnyWidget検証手順](anywidget_README.md)を参照してください。

模擬計測は`plotlab.Dataset`に全件を保持します。グラフだけを指定点数に制限します。
「取得と同時にCSV記録」をオンにし、CSVファイル名を指定すると、計測開始ごとに
時刻付きの新規CSVへ全件を記録します。停止時に閉じ、保存先を診断欄に表示します。
再開時には過去の行を含む別ファイルを作ります。設定変更ではDatasetもリセットします。

起動はプロジェクトのルートで実行します。

```powershell
uv run marimo edit notebooks/streaming_demo.py
```

| 操作 | 確認すること |
| --- | --- |
| 停止状態で、グラフの初期表示を待って「固定信号100点を投入」 | 取得スレッドなしで描画できるか。初回はブラウザ受信が #100 になるか |
| 「取得のみ」を選び、診断の自動更新をオフにして計測を開始。「1秒間の取得を確認」を押す | 描画・診断のタイマーなしで取得数が増えるか |
| HoloViewsのみで計測。診断の自動更新はオフのまま | ブラウザ受信番号が継続して増えるか |
| Marimo refreshのみで計測 | セル再実行でグラフが更新されるか |
| streaming表示を再構築 | 保持済みデータを初期表示できるか。差分更新の成功とは区別する |

診断スナップショットは、取得ワーカーの状態、実取得数、固定信号の点数、
データ保持・Buffer・Python側Bokehモデルの最終番号を表示します。
「診断を1回更新」は状態を読むだけです。
グラフ下の受信番号はブラウザのJavaScriptが更新し、Python側の番号と区別しています。
キャンバスへの描画完了時刻を測定するものではありません。

VS Code内でのみ表示に失敗する場合は、同じファイルを上記コマンドで通常のブラウザから開き、
固定信号・受信番号・再構築の結果を比較してください。両方の画面で同時に編集しないでください。
初期表示より前の更新が失われる場合があるため、グラフと受信欄が表示されるのを待って操作します。

取得と固定信号の回帰テスト:

```powershell
uv run pytest -q
```

ブラウザの回帰テストも含める場合（Windowsではインストール済みのEdgeを使用）:

```powershell
$env:PLOTLAB_BROWSER_TESTS = "1"
uv run pytest -q
```

他の環境ではPlaywrightのブラウザをインストールし、必要なら
`PLOTLAB_BROWSER_CHANNEL`を設定してください。ブラウザ検証を指定しない実行では、
ブラウザテストはスキップします。
