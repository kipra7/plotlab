import csv
import io
import os
import re

import pytest
from test_streaming_demo_browser import page as page  # noqa: PLC0414 -- fixture

pytestmark = pytest.mark.skipif(
    os.environ.get("PLOTLAB_BROWSER_TESTS") != "1", reason="browser opt-in"
)


@pytest.mark.parametrize("page", ["notebooks/realtimeplot_demo.py"], indirect=True)
@pytest.mark.parametrize("show_api", [False, True])
def test_public_api_in_marimo(page, tmp_path, show_api):
    plots = page.locator(".js-plotly-plot")
    from playwright.sync_api import expect

    expect(plots).to_have_count(2, timeout=30000)
    assert plots.first.evaluate("p => p.data.length") == 0
    page.get_by_role("button", name="開始", exact=True).click()
    page.wait_for_timeout(1800)

    def seq(i):
        return plots.nth(i).evaluate("p => p.data[0].customdata.at(-1)")

    assert seq(0) > 0 and seq(1) > 0
    if show_api:
        assert plots.first.evaluate("p => p.data.map(t => t.mode)") == [
            "lines+markers",
            "lines+markers",
        ]
        assert plots.first.locator(".points .point").count() > 0
    # Re-running the start cell invalidates its old mo.Threads.
    previous = seq(1)
    page.get_by_role("button", name="開始", exact=True).click()
    page.wait_for_timeout(1200)
    assert seq(1) > previous
    page.get_by_role("button", name="1枚目を停止", exact=True).click()
    page.wait_for_timeout(400)
    frozen, second = seq(0), seq(1)
    page.wait_for_timeout(1200)
    assert seq(0) == frozen and seq(1) > second
    page.get_by_role("button", name="1枚目を再開", exact=True).click()
    page.wait_for_timeout(1200)
    assert seq(0) > frozen
    page.get_by_role("button", name="測定終了", exact=True).click()
    page.wait_for_timeout(800)
    text = page.locator("body").inner_text()
    assert "'running': False" in text
    assert "'last_error': None" in text
    samples = int(re.search(r"'total_rows': (\d+)", text).group(1))
    assert seq(0) == seq(1) == samples
    lines = (
        max(tmp_path.glob("widget_*.csv"))
        .read_text(encoding="utf-8")
        .splitlines(keepends=True)
    )
    while lines[0].startswith("# "):
        lines.pop(0)
    assert len(list(csv.reader(io.StringIO("".join(lines))))) - 1 == samples
