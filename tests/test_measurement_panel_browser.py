import csv
import os

import pytest
from test_streaming_demo_browser import page as page  # noqa: PLC0414

pytestmark = pytest.mark.skipif(
    os.environ.get("PLOTLAB_BROWSER_TESTS") != "1", reason="browser opt-in"
)


@pytest.mark.parametrize("page", ["notebooks/measurement_panel_demo.py"], indirect=True)
def test_panel_in_marimo(page, tmp_path):
    from playwright.sync_api import expect

    plots = page.locator(".js-plotly-plot")
    readout = page.locator(".measurement-readout")
    expect(plots).to_have_count(2, timeout=30000)
    expect(readout.locator("strong")).to_have_text(["—", "—", "—"])
    page.get_by_role("button", name="測定開始", exact=True).click()
    page.wait_for_function(
        "el => Number(el.dataset.sequence) > 10", arg=readout.element_handle()
    )
    page.wait_for_function(
        "ps => ps.every(p => p.data[0]?.customdata?.length > 0)",
        arg=plots.element_handles(),
    )

    def sequences():
        return plots.evaluate_all("ps => ps.map(p => p.data[0].customdata.at(-1))")

    page.get_by_role("button", name="グラフを固定", exact=True).click()
    expect(readout).to_contain_text("表示固定中")
    frozen = sequences()
    count = int(readout.get_attribute("data-recorded"))
    page.wait_for_function(
        f"el => Number(el.dataset.recorded) > {count + 20}",
        arg=readout.element_handle(),
    )
    assert sequences() == frozen
    # File grows on disk even while both graph snapshots stay unchanged.
    path = next(tmp_path.glob("widget_*.csv"))
    size = path.stat().st_size
    page.wait_for_timeout(600)
    assert path.stat().st_size > size
    page.get_by_role("button", name="最新へ復帰", exact=True).click()
    page.wait_for_function(
        f"el => el.data[0].customdata.at(-1) > {frozen[0]}",
        arg=plots.first.element_handle(),
    )
    page.get_by_role("button", name="測定停止を要求", exact=True).click()
    expect(readout).to_contain_text("停止済み", timeout=10000)
    expect(readout).to_contain_text("CSVを閉じました")
    count = int(readout.get_attribute("data-recorded"))
    page.wait_for_timeout(700)
    assert int(readout.get_attribute("data-recorded")) == count
    rows = list(
        csv.reader(
            line
            for line in path.read_text(encoding="utf-8").splitlines()
            if not line.startswith("#")
        )
    )
    assert len(rows) - 1 == count
    assert sequences() == [count, count]
    expect(readout.locator(".error")).to_be_empty()
