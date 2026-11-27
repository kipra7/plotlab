# AnyWidget検証（2026-10-23）

ステップ3として、AnyWidgetを使うPlotly FigureWidgetの小規模な検証を追加した。
公開ライブラリ本体は変更せず、ステップ2のDatasetを取得・CSV記録にそのまま利用する。

- `notebooks/anywidget_jupyter.py`: コピー用のセルと、環境に依存しない実験用コントローラー。
- `notebooks/anywidget_demo.py`: 同じコントローラーを使うMarimoのUI。
- 操作方法は[検証手順](../notebooks/anywidget_README.md)に記載。

取得用と描画用のワーカーを分け、100 Hzを目標に取得し、5 Hzで2つの独立した図を更新する。
全件はDatasetと時刻付きCSVに保持し、各図への送信だけを最新2,000点に制限する。
2枚は時間–電圧と電圧–電流を表示する。各図の更新を個別に停止・再開できる。
Marimoでは`mo.Thread`を使い、セルの再実行などによる停止要求も確認する。

## 確認したこと

WindowsのEdgeをheadlessで起動し、MarimoとJupyterLabの実際のフロントエンドで確認した。
JupyterLabではコピー用コードを一時的なノートブックへ入れて実行した。

| 項目 | Marimo | JupyterLab |
| --- | --- | --- |
| 2つの独立したFigureWidgetが表示され、データ番号が継続して増える | 確認 | 確認 |
| 1枚目の更新だけ停止しても2枚目が更新する | 確認 | 確認 |
| 更新再開で新しいデータに追いつく | 確認 | 確認 |
| 取得停止時のCSVデータ行数がDatasetの取得数と一致する | 確認 | 確認 |
| 診断タイマーを開始せず取得・描画する | 確認 | 診断タイマーなし |

ブラウザとは別のテストで、フロントエンドなしでもCSV記録が継続すること、
取得中の重複startを防ぐこと、停止後の再開で過去の行も含む新規CSVを作ることを確認した。

検証時の主要バージョン: Python 3.14.9、Marimo 0.25.2、AnyWidget 0.11.0、
Plotly 7.1.0、JupyterLab 4.6.4。依存は開発用グループに追加した。

`PLOTLAB_BROWSER_TESTS=1`で既存のHoloViews／Marimo refresh検証も含めて19件が通過した。
Ruffと`marimo check --strict`も通過。既存のasyncio関連の非推奨警告が4件あった。

## 今回の範囲

図に送信したサンプル番号をタイトルとtraceの`customdata`に含め、ブラウザのPlotlyモデルで番号を確認する。
描画完了時刻やフレームレートを測定するものではない。
Marimoの検証では`on_edits_completed`を待つ方式で更新が止まったため、
今回のデモでは完了通知への依存を外し、送信頻度と送信点数を制限する方式にした。
この現象だけで上流ライブラリの不具合とは断定していない。

100 Hzの達成率、長時間の通信滞留、大規模データ、VS Code内の表示は今回の自動検証に含めていない。
ズーム・パンの保持は`uirevision`を設定し、操作チェック項目に含めたが、自動検証はしていない。
ユーザー環境での使用感を確認してから、RealtimePlotの公開APIと描画バックエンドを決める。

## UIDエラーの追検証

その後、ユーザーからMarimoのブラウザ版とVS Code版が正常に動作し、
VS CodeのJupyter表示でのみ`KeyError: 'uid'`が発生すると報告を受けた。
表示更新だけでは正常と判断できないため、JupyterLabの自動テストにカーネルの非同期例外監視と
素のAnyWidget・空／初期点あり・1枚／2枚の診断ケースを追加した。
診断用`.py`とVS Codeでの手動手順は[UIDエラーの検証](anywidget-uid-investigation.md)に記載する。
以前の19件通過は、非同期例外がないことまで確認した結果ではない。
