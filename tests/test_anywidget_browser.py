import csv
import io
import os
import re

import pytest
from test_streaming_demo_browser import page as page  # noqa: PLC0414 -- pytest fixture

pytestmark = pytest.mark.skipif(
    os.environ.get("PLOTLAB_BROWSER_TESTS") != "1", reason="browser opt-in"
)


@pytest.mark.parametrize("page", ["notebooks/anywidget_demo.py"], indirect=True)
def test_two_widgets_and_independent_pause(page, tmp_path):
    from playwright.sync_api import expect

    page.get_by_role("button", name="取得開始", exact=True).click()
    plots = page.locator(".js-plotly-plot")
    page.wait_for_function(
        """() => {
        const find = root => [...root.querySelectorAll('*')].flatMap(e => [...(e.matches('.js-plotly-plot') ? [e] : []), ...(e.shadowRoot ? find(e.shadowRoot) : [])]);
        const plots = find(document);
        return plots.length === 2 && plots.every(p => p.data?.[0]?.x?.length > 10);
    }""",
        timeout=30000,
    )

    def sequence(index):
        return plots.nth(index).evaluate("p => p.data[0].customdata.at(-1)")

    first = sequence(0)
    page.get_by_role("switch", name="1枚目を更新", exact=True).click()
    page.wait_for_timeout(400)
    frozen = sequence(0)
    second = sequence(1)
    page.wait_for_timeout(800)
    assert sequence(0) == frozen and sequence(1) > second and frozen >= first, (
        page.locator("body").inner_text()
    )
    page.get_by_role("switch", name="1枚目を更新", exact=True).click()
    page.wait_for_timeout(700)
    assert sequence(0) > frozen
    page.get_by_role("button", name="取得停止", exact=True).click()
    page.get_by_role("button", name="診断を1回更新", exact=True).click()
    expect(
        page.get_by_text(re.compile(r"取得数: [1-9]\d* / 動作中: False"))
    ).to_be_visible()
    text = page.locator("body").inner_text()
    samples = int(re.search(r"取得数:\s*(\d+)", text).group(1))
    assert "エラー: ()" in text
    lines = (
        next(tmp_path.glob("widget_*.csv"))
        .read_text(encoding="utf-8")
        .splitlines(keepends=True)
    )
    while lines and lines[0].startswith("# "):
        lines.pop(0)
    assert len(list(csv.reader(io.StringIO("".join(lines))))) - 1 == samples
    stopped = (sequence(0), sequence(1))
    page.wait_for_timeout(600)
    assert (sequence(0), sequence(1)) == stopped
