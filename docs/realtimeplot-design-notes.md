# AnyWidgetを使うRealtimePlotの共通API案

初版を実装済み。現行仕様とデフォルト（2 Hz・10,000行）は
[RealtimePlotの説明](realtimeplot.md)を参照してください。以下は検討時の設計メモです。

MarimoとJupyterで1つの`RealtimePlot`を提供することは可能と考える。
現在のデモも、取得・描画更新は共通の`WidgetDemo`で、表示側だけを分けている。
次に切り出す`RealtimePlot`はDatasetを読み取って描画する役割とし、測定の開始やCSV保存はDataset側に残す。
この文書は実装前の設計案を記録したものである。

## 利用イメージ

```python
from plotlab import Dataset, RealtimePlot

data = Dataset({"time": "Time (s)", "voltage": "Voltage (V)"})
plot = RealtimePlot(data, x="time", y="voltage", refresh_hz=5, max_points=2000)
plot  # セルの最後に置いて表示する。Marimo / Jupyterで共通。
```

表示後、別セルで`plot.start()`を実行し、以後ユーザーの測定コードが`data.append(...)`する。
`plot.stop()`は描画更新の停止、`plot.close()`は停止とWidgetの破棄を担う。
測定とCSV記録の終了とは分ける。2枚なら同じDatasetを参照するRealtimePlotを2つ作る。
初回は明示的な開始を採用し、表示前に更新を送ってしまう問題を避ける。

## 内部で吸収する差

| 部分 | 共通処理 | 環境ごとの処理 |
| --- | --- | --- |
| データ | Datasetのsnapshot、送信点数・頻度の制限、列の検証 | なし |
| 描画 | Plotly FigureWidgetの作成と更新 | なし |
| 表示 | 利用者はセル末尾に`plot`を置く | Jupyterは`_repr_mimebundle_`でWidgetの表現を返す。Marimoは`_display_`から`mo.ui.anywidget`を返す |
| 終了 | stop / close、重複start防止 | Marimoはセルの再実行・無効化の停止要求を扱い、Jupyterは明示的な停止とカーネル終了を扱う |

Marimoの`_display_`と、AnyWidgetの`_repr_mimebundle_`転送はそれぞれ公式に説明されている。
表示用の薄い処理に限って差を吸収し、ユーザーの測定コードに環境判定を要求しない設計にできる。
Marimoは必要時だけimportし、Dataset単体の利用には描画依存を要求しない。
同じWidgetの複数表示ではモデルを共有するため、独立した図が必要なときはインスタンスを分ける。

表示ラッパーはキャッシュし、表示のたびにWidgetや更新ワーカーを作り直さない。
セルのリアクティブ再実行で更新ワーカーが意図せず停止しないこと、
再実行・close・再表示時に重複ワーカーが残らないことは、共通クラスの実装時に両環境で検証する。
表示プロトコルの共通化でVS CodeのUID欠落が解消するわけではなく、これは別途確認する必要がある。

## バックエンドの判断

AnyWidgetはWidgetの通信・表示の基盤で、今回のグラフ描画を担うのはPlotlyである。
まずAnyWidget + Plotlyを候補として継続し、UID診断で問題の範囲を絞る。
表示方法の違いだけを理由にHoloViewsへ切り替える必要はない。
VS Code Jupyterでの問題が回避できず利用要件を満たせない場合に、HoloViews Streamingを比較候補に戻す。
初回から汎用的なバックエンド抽象化や独自のJavaScript描画実装は追加しない。

参考:

- [Marimo: Displaying objects](https://docs.marimo.io/guides/integrating_with_marimo/displaying_objects/)
- [Marimo: AnyWidget](https://docs.marimo.io/api/inputs/anywidget/)
- [AnyWidget: wrapperへの表現の転送](https://github.com/manzt/anywidget/blob/main/packages/anywidget/CHANGELOG.md#099)
