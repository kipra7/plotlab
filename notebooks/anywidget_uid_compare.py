# %% 1. このファイルは5ブロックを別セルにコピーして順番に実行する。
"""Compare plain AnyWidget and a seeded Plotly figure in VS Code Jupyter."""

import importlib.util
import json
from pathlib import Path

from IPython.display import display

# プロジェクトルート、またはnotebooksを作業ディレクトリにする。
_probe_path = Path("notebooks/anywidget_uid_probe.py")
if not _probe_path.is_file():
    _probe_path = Path("anywidget_uid_probe.py")
_spec = importlib.util.spec_from_file_location("uid_probe_definitions", _probe_path)
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)  # 診断定義だけを読み込み、表示セルは実行しない。
UidComparison = _module.UidComparison

# %% 2. 表示。Counter: 0のボタンを1回押し、Counter: 1になることを確認する。
# グラフは1点だけなので線が見えなくても正常。例外の有無も確認する。
if __name__ == "__main__":
    if "comparison" in globals():
        globals()["comparison"].close()
    comparison = UidComparison(frontend="vscode-jupyter")  # ブラウザ版ならjupyterlab
    display(*comparison.widgets)

# %% 3. 初期表示とクリックの応答を待って実行。未判定なら待ってこのセルを再実行。
if __name__ == "__main__":
    print(json.dumps(comparison.capture("initial"), ensure_ascii=False, indent=2))

# %% 4. 1回だけ実行。Counter: 2とグラフの折れ線・update #1を確認する。
# 表示と応答を待ってから次のセルへ進む。全セル一括実行はしない。
if __name__ == "__main__":
    comparison.update()

# %% 5. 更新後の通知を記録・保存。未判定なら待ってこのセルだけ再実行する。
if __name__ == "__main__":
    comparison.capture("after_update")
    print(json.dumps(comparison.report(), ensure_ascii=False, indent=2))
    print("保存先:", comparison.save_report())
    # 確認が済んだら別セルで comparison.close()。次回セル2でも前のWidgetを閉じる。
