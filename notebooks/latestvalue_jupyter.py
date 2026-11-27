# %% 1. 作成と表示。このブロックを最初のセルへコピー。
from plotlab import Dataset, LatestValue

# 作成セルを再実行する場合、古い表示のワーカーを先に終了する。
if "readouts" in globals():
    for _old in globals()["readouts"]:
        _old.close()

data = Dataset(
    {
        "voltage": "Voltage (V)",
        "current": "Current (A)",
        "temperature": "Temperature (K)",
    }
)
voltage = LatestValue(data, column="voltage", format=".4f")
current = LatestValue(data, column="current", format=".6f")
temperature = LatestValue(data, column="temperature", format=".3f")
readouts = (voltage, current, temperature)
for _value in readouts:
    _value.show()

# %% 2. 表示後に開始。このセルは繰り返し実行可能。
for _value in readouts:
    _value.start()
_count = len(data) + 1
data.append(voltage=_count / 10, current=_count / 1000, temperature=300 + _count / 100)

# %% 3. 電圧表示だけ停止。他の表示とデータ追加は継続可能。
voltage.stop()
data.append(voltage=0.5, current=0.005, temperature=300.5)
# voltage.start() で再開。voltage.update() で一度だけ反映。

# %% 4. 終了。データ取得・CSV保存は別途測定コード側で管理する。
for _value in readouts:
    _value.close()
