"""Opt in with PLOTLAB_BROWSER_TESTS=1; uses Edge on Windows."""

import csv
import io
import os
import re
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("PLOTLAB_BROWSER_TESTS") != "1",
    reason="Set PLOTLAB_BROWSER_TESTS=1 to run the real browser checks",
)

# Windows' Proactor event loop logs this when the browser drops its socket
# first during teardown. It is server shutdown noise, not a notebook error.
_WINDOWS_DISCONNECT_NOISE = re.compile(
    r"Exception in callback _ProactorBasePipeTransport\._call_connection_lost\(.*\)\n"
    r"handle: .*\n"
    r"Traceback \(most recent call last\):\n"
    r"(?:[ \t].*\n)*"
    r"ConnectionResetError: \[WinError 10054\].*(?:\n|$)"
)


def _server_log_errors(path):
    """Return the Marimo log without the known, harmless disconnect noise."""
    return _WINDOWS_DISCONNECT_NOISE.sub("", path.read_text(encoding="utf-8"))


@pytest.fixture
def page(tmp_path, request):
    from playwright.sync_api import sync_playwright

    root = Path(__file__).resolve().parents[1]
    notebook = getattr(request, "param", "notebooks/streaming_demo.py")
    if getattr(request.node, "callspec", None) and request.node.callspec.params.get(
        "show_api"
    ):
        # Exercise show() in a temporary copy; never edit a live user notebook.
        source = (root / notebook).read_text(encoding="utf-8")
        source = source.replace("    plot1\n", "    plot1.show()\n")
        source = source.replace("    plot2\n", "    plot2.show()\n")
        source = source.replace(
            'x="time", y="voltage"',
            'x="time", y=["voltage", "current"], mode="lines+markers"',
        )
        target = tmp_path / "realtimeplot_show.py"
        target.write_text(source, encoding="utf-8")
        notebook = str(target)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with (tmp_path / "marimo.log").open("w", encoding="utf-8") as log:
        server = subprocess.Popen(
            [
                "uv",
                "run",
                "marimo",
                "run",
                notebook,
                "--headless",
                "--no-token",
                "--port",
                str(port),
                "--session-ttl",
                "1",
                *(
                    ["--", "--csv-path", str(tmp_path / "widget.csv")]
                    if getattr(request, "param", "")
                    in (
                        "notebooks/anywidget_demo.py",
                        "notebooks/realtimeplot_demo.py",
                        "notebooks/measurement_panel_demo.py",
                    )
                    else []
                ),
            ],
            cwd=root,
            env={
                **os.environ,
                "PYTHONPATH": str(root / "notebooks")
                + os.pathsep
                + os.environ.get("PYTHONPATH", ""),
            },
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        try:
            url = f"http://127.0.0.1:{port}"
            for _ in range(100):
                try:
                    urllib.request.urlopen(url, timeout=1).close()
                    break
                except OSError:
                    if server.poll() is not None:
                        pytest.fail(
                            (tmp_path / "marimo.log").read_text(encoding="utf-8")
                        )
                    time.sleep(0.1)
            else:
                pytest.fail("Marimo server did not start")
            with sync_playwright() as playwright:
                channel = os.environ.get(
                    "PLOTLAB_BROWSER_CHANNEL",
                    "msedge" if os.name == "nt" else "chromium",
                )
                browser = playwright.chromium.launch(channel=channel, headless=True)
                browser_page = browser.new_page(
                    viewport={"width": 1200, "height": 1800}
                )
                browser_page.goto(url)
                if getattr(request, "param", "") in (
                    "notebooks/anywidget_demo.py",
                    "notebooks/realtimeplot_demo.py",
                    "notebooks/measurement_panel_demo.py",
                    "notebooks/latestvalue_demo.py",
                ):
                    errors = []
                    browser_page.on(
                        "pageerror", lambda error: errors.append(str(error))
                    )
                    browser_page.get_by_role(
                        "button",
                        name=(
                            "更新開始"
                            if "latestvalue" in request.param
                            else "測定開始"
                            if "measurement_panel" in request.param
                            else "開始"
                            if "realtimeplot" in request.param
                            else "取得開始"
                        ),
                        exact=True,
                    ).wait_for(timeout=45000)
                    try:
                        yield browser_page
                    finally:
                        browser_page.screenshot(
                            path=str(tmp_path / "anywidget-demo.png"), full_page=True
                        )
                        browser.close()
                    assert not errors, errors
                    if (
                        "realtimeplot" in request.param
                        or "measurement_panel" in request.param
                        or "latestvalue" in request.param
                    ):
                        server_log = _server_log_errors(tmp_path / "marimo.log")
                        assert "Traceback" not in server_log, server_log
                    return
                browser_page.get_by_role(
                    "button", name="固定信号100点を投入", exact=True
                ).wait_for(timeout=45000)
                browser_page.wait_for_function(
                    """() => (window.Bokeh?.documents || []).some(doc => doc.get_model_by_name('plotlab_stream_receipt'))""",
                    timeout=30000,
                )
                try:
                    yield browser_page
                finally:
                    browser_page.screenshot(
                        path=str(tmp_path / "streaming-demo.png"), full_page=True
                    )
                    browser.close()
        finally:
            if server.poll() is None:
                if os.name == "nt":
                    subprocess.run(
                        ["taskkill", "/PID", str(server.pid), "/T", "/F"],
                        check=False,
                        capture_output=True,
                    )
                else:
                    server.terminate()
                server.wait(timeout=10)


def receipt_sequence(page):
    return page.evaluate(r"""() => {
        const receipts = (window.Bokeh?.documents || []).map(doc => doc.get_model_by_name('plotlab_stream_receipt')).filter(Boolean);
        const text = receipts.at(-1)?.text || '';
        return Number(text.match(/#(\d+)/)?.[1] || 0);
    }""")


def measured_count(page):
    text = page.locator("body").inner_text()
    return int(re.search(r"取得ワーカー:.*?取得数:\s*(\d+)", text).group(1))


def test_fixed_signal_and_background_streaming_without_diagnostics(page):
    from playwright.sync_api import expect

    page.get_by_role("button", name="固定信号100点を投入", exact=True).click()
    expect(
        page.get_by_text("ブラウザ受信: 最終サンプル #100 / 100点", exact=True)
    ).to_be_visible(timeout=15000)
    assert any(
        canvas.evaluate("el => el.width") > 100
        for canvas in page.locator("canvas").all()
    )

    # Disable diagnostic output, then stream without any native refresh cell.
    page.get_by_role("switch", name="診断表示を自動更新", exact=True).click()
    page.get_by_role("combobox").first.select_option(label="HoloViewsのみ")
    page.wait_for_function(
        r"""() => {
        const receipts = (window.Bokeh?.documents || []).map(doc => doc.get_model_by_name('plotlab_stream_receipt')).filter(Boolean);
        return receipts.length > 1 && !receipts.at(-1).text.includes('#');
    }""",
        timeout=15000,
    )
    page.get_by_role("switch", name="計測中", exact=True).click()
    page.wait_for_function(
        r"""() => {
        const receipts = (window.Bokeh?.documents || []).map(doc => doc.get_model_by_name('plotlab_stream_receipt')).filter(Boolean);
        return Number(receipts.at(-1)?.text.match(/#(\d+)/)?.[1] || 0) > 20;
    }""",
        timeout=15000,
    )
    first = receipt_sequence(page)
    page.wait_for_timeout(700)
    assert receipt_sequence(page) > first
    page.get_by_role("button", name="1秒間の取得を確認", exact=True).click()
    result = page.get_by_text(re.compile(r"^1秒観測: 取得数"))
    expect(result).to_be_visible(timeout=10000)
    assert int(re.search(r"（\+(\d+)点）", result.inner_text()).group(1)) > 0

    page.get_by_role("switch", name="計測中", exact=True).click()
    page.wait_for_timeout(600)
    stopped = receipt_sequence(page)
    page.wait_for_timeout(600)
    assert receipt_sequence(page) == stopped
    page.get_by_role("button", name="streaming表示を再構築", exact=True).click()
    expect(
        page.get_by_text(
            f"初期表示: 最終サンプル #{stopped} / 追加更新は未受信",
            exact=True,
        )
    ).to_be_visible(timeout=15000)


def test_acquisition_only_and_native_refresh(page, tmp_path):
    from playwright.sync_api import expect

    page.get_by_role("switch", name="診断表示を自動更新", exact=True).click()
    filename = page.get_by_role(
        "textbox", name="CSVファイル名（時刻を自動付加）", exact=True
    )
    filename.fill(str(tmp_path / "measurement.csv"))
    filename.press("Tab")
    page.get_by_role("switch", name="取得と同時にCSV記録", exact=True).click()
    page.get_by_role("combobox").first.select_option(label="取得のみ（描画しない）")
    page.get_by_role("switch", name="計測中", exact=True).click()

    page.wait_for_timeout(300)
    page.get_by_role("button", name="診断を1回更新", exact=True).click()
    expect(page.get_by_text(re.compile(r"取得ワーカー: 動作中"))).to_be_visible(
        timeout=10000
    )
    # Wait for the requested snapshot, rather than the start-time count of zero.
    expect(
        page.get_by_text(re.compile(r"取得ワーカー:.*取得数:\s*[1-9]\d*"))
    ).to_be_visible(timeout=10000)
    first = measured_count(page)
    page.wait_for_timeout(600)
    assert measured_count(page) == first, "Diagnostic display should stay frozen"
    page.get_by_role("button", name="診断を1回更新", exact=True).click()
    page.wait_for_timeout(300)
    assert measured_count(page) > first

    page.get_by_role("combobox").first.select_option(label="Marimo refreshのみ")
    page.wait_for_function(
        """() => (window.Bokeh?.documents || []).some(doc => {
        const models = [...doc._all_models.values()];
        return models.some(m => m.type === 'Title' && m.text === 'Marimo refresh')
            && models.some(m => m.type === 'ColumnDataSource' && m.data.time?.length > 10);
    })""",
        timeout=15000,
    )
    page.get_by_role("switch", name="計測中", exact=True).click()
    page.wait_for_timeout(700)
    page.get_by_role("button", name="診断を1回更新", exact=True).click()
    expect(page.get_by_text(re.compile(r"取得ワーカー: 停止中"))).to_be_visible(
        timeout=10000
    )
    files = sorted(tmp_path.glob("measurement_*.csv"))
    assert files
    lines = files[-1].read_text(encoding="utf-8").splitlines(keepends=True)
    while lines and lines[0].startswith("# "):
        lines.pop(0)
    assert len(list(csv.reader(io.StringIO("".join(lines))))) - 1 == measured_count(
        page
    )
