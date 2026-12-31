# Plotlabで電圧を表示・記録する

**実機は不要です。** 2本の電圧波形を約5秒間表示し、50行のCSVを残します。JupyterLabでコード枠を1セルずつ上から実行してください。

グラフとCSVは、どちらも同じ `Dataset` を見ています。測定ループで値を1回取得し、`append()` で1行追加すれば、表示用に測り直す必要はありません。

## 準備

Python 3.12以上を使います。このガイドを含む `plotlab` フォルダーで、次のコマンドをターミナルから実行してください。既にJupyterLabがある場合も、同じPython環境にインストールします。

```bash
python -m pip install ".[plotly]" jupyterlab
python -m jupyter lab
```

新しいPythonノートブックを開きます。セルに貼るのはここから下のPythonコードです。

| 使いたい機能 | インストールするもの |
|---|---|
| データ保持とCSVだけ | `python -m pip install .` |
| 最新値の数値表示も使う | `python -m pip install ".[widgets]"` |
| グラフと数値表示の両方 | `python -m pip install ".[plotly]"` |

## 1　記録する列を決める

```python
import math
import time
import plotlab
from plotlab import Dataset, LatestValue, RealtimePlot

data = Dataset(
    columns={"t": "経過時間 (s)", "a": "CH1 (V)", "b": "CH2 (V)"},
    metadata={"sample": "練習用", "source": "simulation"},
)
```

`a` はコードから使う列キー、`CH1 (V)` はグラフやCSVに載る表示名です。単位は表示用なので、値をVからmVに換算するときは数値も1,000倍してください。試料名や測定条件は `metadata` に入れておくとCSVの冒頭に残ります。

## 2　グラフと最新値を置く

```python
plot = RealtimePlot(
    data, x="t", y=["a", "b"], name="voltage-plot",
    mode="lines+markers", marker_size=5,
)
plot.configure(ylabel="電圧 (V)")
value = LatestValue(data, column="a", format=".4f", name="ch1-value")
plot.show()
value.show()
```

空のグラフと「—」が出れば準備完了です。`show()` は表示場所を作り、次のセルの `start()` が定期更新を始めます。同じ `name` の表示を作り直すと前の表示を閉じるので、グラフと数値には別々の名前を付けます。

## 3　50回測ってCSVに保存する

```python
plot.start()
value.start()
try:
    with data.record_csv("practice.csv", timestamp=True) as recording:
        print("保存先", recording.path)
        start = time.monotonic()
        for _ in range(50):
            t = time.monotonic() - start
            data.append(t=t, a=0.01 * math.sin(t), b=0.01 * math.cos(t))
            time.sleep(0.1)
finally:
    plotlab.stop_all()
```

`with` の内側で追加した行は、その都度ファイルに書き込まれます。インデントが戻るとファイルが閉じます。途中でカーネルの「割り込み」を使った場合も、通常は `finally` まで実行されます。

約0.1秒おきに測定し、表示は既定で毎秒2回更新します。描画のたびに何点かまとめて増えても正常です。`sleep` に加えて処理時間がかかるので、横軸には実際の経過時間を使います。

## 4　行数と保存先を確かめる

```python
print("取得行数", len(data))
print("最終行", data.snapshot(limit=1).rows)
print("ファイルあり", recording.path.is_file())
```

最初の実行で `50` と `True` が出れば成功です。CSVはUTF-8で、先頭の `#` 行には測定条件などが入ります。pandasがある環境では `pd.read_csv(recording.path, comment="#")` で表だけを読めます。

> **もう一度測るとき**　新しい50行だけを保存するならセル1から実行します。セル3だけを繰り返すと既存の行も次のCSVに含まれ、2回目は100行になります。`timestamp=True` が付ける時刻はファイル名の一部です。

## よく使う操作

| 目的 | 書き方 |
|---|---|
| 1系列だけ表示する | 作成時に `y="a"` |
| 最初の1点も見える散布図にする | `plot.configure(mode="markers", marker_size=7)` |
| 線だけで直近500行を表示する | `plot.configure(mode="lines", max_points=500)` |
| 図だけ停止し、再開する | `plot.stop()` の後に `plot.start()` |
| 表示を手動で更新する | `plot.update()` |
| 描画エラーを確認する | `plot.status()["last_error"]` |
| 既にある全行を別名で保存する | `data.save_csv("copy.csv", timestamp=True)` |
| すべての図と数値表示を破棄する | `plotlab.close_all()` |

**表示を止めても測定とCSV記録は続きます。** `stop_all()` は同じPythonプロセス内の全表示を停止します。別の実験の表示を残す場合は個別に `plot.stop()`、`value.stop()` を使います。`close()` の後は表示を作り直してください。

## 測定中に困ったら

- **グラフが動かない**　`len(data)` が増えているか、`plot.status()` の `running` と `last_error` を確認します。セル1だけを再実行すると既存の図は古いDatasetを見続けるので、セル2も再実行します。
- **欠測がある**　欠けた列も省略せず `None` を渡します。例えば `data.append(t=6.0, a=None, b=0.002)` ならCH1の線だけが途切れます。
- **CSV書き込みエラー**　追加に成功して書き込みに失敗した行はメモリに残ります。同じ行を再追加せず、`with` を抜けてから、書き込める別の場所に `data.save_csv("recovery.csv", timestamp=True)` で退避します。保存を確認するまでカーネルを再起動しないでください。
- **長時間測定**　`max_points` は表示範囲だけを制限します。CSV記録中も全行がメモリに残るので、試料や測定区間ごとにデータを保存して新しいDatasetに切り替えます。既定の毎行flushでも電源断への保証はありません。
