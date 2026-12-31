# LatestValue

Datasetの1列について、最新行の値をAnyWidgetで数値表示します。
MarimoとJupyterLabで同じAPIを使い、Plotlyは必要ありません。

```powershell
uv add "plotlab[widgets]"
```

このリポジトリを開発環境で使う場合は`uv sync`で準備できます。

```python
from plotlab import Dataset, LatestValue

data = Dataset({"voltage": "Voltage (V)", "current": "Current (A)"})
voltage = LatestValue(data, column="voltage", format=".4f")
voltage.show()  # 呼び出したセルへ表示。セル末尾にvoltageを置く方法にも対応。
```

表示した後、別セルで更新を開始します。

```python
voltage.start()
```

測定コードから行を追加すると、既定の2 Hzで表示に反映します。

```python
data.append(voltage=0.12345, current=0.001)
```

表示は`Voltage (V)`と`0.1235`になります。カラムの表示名をそのままラベルに使います。
複数列を表示する場合は、同じDatasetから列ごとにLatestValueを作成します。

## API

```python
LatestValue(data, *, column, refresh_hz=2, format=".6g", name=None)
```

再実行時に同名の古い表示を閉じるには `name="voltage-display"` のように指定します。
名前はRealtimePlotと共通です。[再実行と一括停止](realtimeplot.md#notebookでの再実行)も参照してください。

`refresh_hz`は正の有限数。`format`はPythonの数値書式指定で、`".4f"`が小数点以下4桁、
`".3e"`が指数表記、既定の`".6g"`が有効数字6桁です。`"{:.4f}"`という括弧付きの形式は使いません。
整数には`"04d"`なども指定できますが、実データの型と合わない書式は更新時のエラーになります。

| API | 動作 |
| --- | --- |
| `show()` | 現在の値を表示。定期更新は開始しない |
| `start()` | 定期更新を開始。繰り返してもワーカーを増やさない |
| `update()` | 最新行を一度だけ反映 |
| `stop()` | ワーカーを停止し、最新値を最後に一度反映。再開可能 |
| `close()` | ワーカーとWidgetを破棄。繰り返し可能 |
| `status()` | `running`、`closed`、`column`、`total_rows`、`last_sequence`、`last_error`、`refresh_hz`を返す |
| `widget` | 最新値を反映して内部AnyWidgetを返す。定期更新は開始しない |

操作メソッドの戻り値は`None`です。close後はstart・update・show・widget取得がRuntimeErrorになります。
statusはclose後も確認できます。widgetの同一性は保持し、複数セルへ再表示しても同じ値を共有します。

未取得・None・NaN・正負の無限大は「—」を表示し、過去の値を表示し続けることはありません。
文字列やboolは数値として扱いません。手動更新のエラーは呼び出し元へ返し、定期更新のエラーは
警告とstatusに残して更新を止めます。失敗時は表示を「—」にします。正常な行を追加後、再開可能です。
stopは最終反映を行うため、不正な最新行があれば例外を返します。最終反映不要ならcloseを使います。

常に`snapshot(limit=1)`で最新行だけを読みます。同じ表示文字列は再送せず、最後に反映した行番号だけを進めます。
データ取得・CSV保存はDatasetと測定コードが管理し、LatestValueはデータを変更しません。

## 環境と終了処理

AnyWidget対応のノートブック表示環境が必要です。通常のPythonコードでも生成・updateはできますが、
ターミナルにGUIウィンドウを開く機能はありません。Marimoでは表示部分だけ既存のAnyWidget連携を使い、
ワーカーにはmo.Threadを使用します。開始セルの再実行・削除・中断時の停止要求にも応じます。

JupyterLabでは明示的なstop・closeを使ってください。作成セルを再実行する場合は、古いインスタンスを
先にcloseしてください。表示・更新を止めても、測定処理とCSV記録は継続できます。

Marimoデモ:

```powershell
uv run marimo edit notebooks/latestvalue_demo.py
```

JupyterLabへコピーするセルは`notebooks/latestvalue_jupyter.py`にあります。
これらのデモにあるボタンは検証用で、LatestValue自体には含まれません。
