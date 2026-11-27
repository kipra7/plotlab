# VS Code JupyterのUIDエラーを調べる

対象は`KeyError: 'uid'`。Marimo（ブラウザ・VS Code）と通常ブラウザのJupyterLabでは正常、
VS CodeのJupyter表示で発生するとの報告を受けている。
現在のPlotlyは、フロントエンドから返る`_js2py_traceDeltas`の各要素に`uid`があることを前提にする。
UIDがどの段階で失われるかは、まだ特定していない。

## 手動の再現テスト

### 今回の小さな切り分け：counterとseeded-one

`notebooks/anywidget_uid_compare.py`を追加した。今回はこのファイルを使うと、
ケースを書き換えずに2つを表示し、初期表示後と更新後を1つのJSONにまとめられる。
既存の`anywidget_uid_probe.py`から定義を読み込むため、作業ディレクトリは
プロジェクトルートまたは`notebooks`とする。測定・CSV・バックグラウンドスレッドは使わない。

VS Codeの新規Jupyterノートブックに`# %%`ごとの5ブロックを別々にコピーする。

1. セル1で定義を読み込む。
2. セル2で表示し、**Counter: 0のボタンを1回押してCounter: 1を確認する**。
   グラフは初期値1点なので、線が見えなくても正常。
3. 表示と応答を待ってセル3を実行する。`initial`に初期結果を記録する。
   `inconclusive`ならクリックや通知を確認し、セル3を再実行する。
   `failed`なら失敗の記録としてそのまま次へ進める。
4. セル4を**1回だけ**実行し、Counter: 2とグラフの折れ線・`update #1`を確認する。
5. 表示と応答を待ってセル5を実行する。`after_update`を記録し、
   `uid_compare_counter_seeded-one_日時.json`を作業ディレクトリに保存する。
   通知待ちならセル4ではなくセル5だけを再実行する。保存先はセルの出力に表示する。

終わったら別セルで`comparison.close()`を実行する。セル2の再実行時にも古いWidgetを閉じる。
全セル一括実行はしない。通常ブラウザでも比較する場合はセル2の`frontend`を`"jupyterlab"`にする。
画面で値と線が変わることも確認する。Python側の通知記録は描画完了時刻を保証するものではない。

| 結果 | 読み取れる範囲 |
| --- | --- |
| counter成功、seeded-one失敗 | 素のAnyWidgetは往復できている。空データに限定されないFigureWidget同期の問題として絞る |
| 両方成功 | 今回の観測では正常。既存のempty-one失敗と比較し、空データの影響を候補にする |
| counterが未判定 | クリック未実施・通知待ちなどを確認。通信障害とはまだ断定しない |
| seeded-oneが未判定 | UIDを持つ通知を待つ。更新後は初期通知だけを根拠に正常判定しない |

### 個別のケースを調べる場合

`notebooks/anywidget_uid_probe.py`を使う。既存の測定用ノートブックを変更せず、
VS Codeで新規のJupyterノートブックを作り、`# %%`ごとの5ブロックを別セルにコピーする。
同じ内容を通常のJupyterLabでも実行すると比較できる。
Dataset、CSV、取得スレッドを使わずに表示・同期だけを調べるテストである。

1. セル1のクラス定義全体を実行する。
2. セル2の`case`を下表から選び、実行する。表示後、1秒程度待つ。
3. セル3で初期表示後の報告を読む。
4. セル4でPythonから更新し、1秒程度待ってからセル3を再実行する。
5. セル5でJSONを保存し、Widgetを閉じる。ケースを変えてセル2から繰り返す。

| case | 調べること |
| --- | --- |
| `counter` | Plotlyを使わない素のAnyWidget。画面のボタンを押した値がセル3に返るか。セル4で表示値も増えるか |
| `empty-one` | 空の線を持つFigureWidgetを1枚表示 |
| `seeded-one` | 最初から1点あるFigureWidgetを1枚表示 |
| `empty-two` | 空の線を持つFigureWidgetを2枚表示 |
| `seeded-two` | 最初から1点あるFigureWidgetを2枚表示 |

再表示も調べる場合は、セル4の`display(*probe.widgets)`を実行する。
通常のJupyterLabではセル3とセル5の`frontend`を`"jupyterlab"`にする。
VS Code拡張のバージョンはJSONから自動取得しないため、比較時には別途控える。
全セルの一括実行はしない。フロントエンドからの非同期応答を待って段階ごとに確認する。

JSONには、環境とパッケージの版、ケース名、通知の受信数、Python側と受信側のUID、
通知のキー一覧、例外を記録する。通知の詳細は最新100件を保持し、受信数と欠落数は累計で残す。

| status | 意味 |
| --- | --- |
| `failed` | UIDの欠落または例外を観測した |
| `no_error_observed` | 通知を受信し、この観測範囲で欠落・例外がなかった |
| `inconclusive` | 通知をまだ受信していない。正常とは判定しない |

`counter`は`counter_received`と`counter_value`で確認する。
図が表示されただけでは双方向同期の成功とはしない。
Plotlyの`set_state`を継承して入力と例外を記録するが、元の処理は実行し、例外も再送出する。
診断のための継承であり、エラーを抑制する修正ではない。
この診断はPlotlyの内部通知名を参照するため、版を上げた際には確認が必要である。

## 自動テスト

```powershell
uv run pytest -q tests/test_anywidget_uid_probe.py
$env:PLOTLAB_BROWSER_TESTS = "1"
uv run pytest -q tests/test_anywidget_jupyter_browser.py
```

単体テストは、UIDのない通知を意図的に入力し、元と同じ例外が出て診断にも記録されることを確認する。
これは不正通知への反応の確認であり、VS Codeで不正通知が生成される原因の再現ではない。

JupyterLabのブラウザテストでは、元の2グラフ測定デモに加え、上の5ケースを表示・更新する。
通知に欠落がないこと、素のAnyWidgetの往復通信、JavaScriptの未処理例外、
カーネルのIOPubエラーを確認する。監視の有効性は意図的な例外を送って検査し、その1件だけを除外する。
テスト用一時ディレクトリに`uid-probes.json`と`kernel-errors.json`を保存する。

VS Codeの拡張ホストを使う自動テストは追加していない。
通常ブラウザの自動テストと、VS Codeでの上記手動再現は区別する。
実際の受信内容を比較するまでは、空データや複数図が原因とも、AnyWidget全般の問題とも断定しない。

今回のWindows / Edgeでの実行では、5ケースとも通常ブラウザのJupyterLabで確認でき、
UID欠落・予期しないIOPubエラー・JavaScriptの未処理例外は検出されなかった。
既存のMarimo・HoloViews・Dataset検証を含む22テストが通過し、Ruffも通過した。
VS Codeでの結果は、上記手順による追加の記録が必要である。
