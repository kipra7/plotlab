"""Real Marimo and JupyterLab frontends, without a plotting engine."""

import os
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest
from test_streaming_demo_browser import page as page  # noqa: PLC0414

pytestmark = pytest.mark.skipif(
    os.environ.get("PLOTLAB_BROWSER_TESTS") != "1", reason="browser opt-in"
)


@pytest.mark.parametrize("page", ["notebooks/latestvalue_demo.py"], indirect=True)
def test_marimo_latest_values(page):
    from playwright.sync_api import expect

    cards = page.locator(".plotlab-latest-value")
    numbers = cards.locator(".plotlab-value-text")
    expect(cards).to_have_count(3)
    expect(numbers).to_have_text(["—", "—", "—"])
    expect(cards.locator(".plotlab-value-label")).to_have_text(
        ["Voltage (V)", "Current (A)", "Temperature (K)"]
    )
    page.get_by_role("button", name="更新開始", exact=True).click()
    page.get_by_role("button", name="サンプルを追加", exact=True).click()
    expect(numbers).to_have_text(["0.1000", "0.001000", "300.010"])
    # Re-running the start cell cancels the old mo.Threads, then replaces them.
    page.get_by_role("button", name="更新開始", exact=True).click()
    page.get_by_role("button", name="電圧表示だけ停止", exact=True).click()
    page.get_by_role("button", name="サンプルを追加", exact=True).click()
    expect(numbers).to_have_text(["0.1000", "0.002000", "300.020"])
    page.get_by_role("button", name="電圧表示を再開", exact=True).click()
    expect(numbers).to_have_text(["0.2000", "0.002000", "300.020"])
    page.get_by_role("button", name="全表示を停止", exact=True).click()
    page.wait_for_timeout(400)
    page.get_by_role("button", name="サンプルを追加", exact=True).click()
    page.wait_for_timeout(800)
    expect(numbers).to_have_text(["0.2000", "0.002000", "300.020"])


@pytest.fixture
def lab(tmp_path):
    """A disposable Lab server and kernel; never open the user's notebooks."""
    import nbformat
    from jupyter_client import BlockingKernelClient
    from playwright.sync_api import sync_playwright

    root = Path(__file__).resolve().parents[1]
    setup = (
        (root / "notebooks/latestvalue_jupyter.py")
        .read_text(encoding="utf-8")
        .split("# %% 2.")[0]
    )
    # Redisplay from a frontend callback so Lab owns the output's request.
    setup += """
import ipywidgets as widgets
from IPython.display import display
redisplay_output = widgets.Output()
redisplay = widgets.Button(description='Redisplay value')
def redisplay_value(_):
    with redisplay_output:
        voltage.show()
redisplay.on_click(redisplay_value)
display(redisplay, redisplay_output)
"""
    nbformat.write(
        nbformat.v4.new_notebook(
            cells=[nbformat.v4.new_code_cell(setup)],
            metadata={
                "kernelspec": {
                    "display_name": "Python 3",
                    "language": "python",
                    "name": "python3",
                }
            },
        ),
        tmp_path / "latest.ipynb",
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with (tmp_path / "jupyter.log").open("w", encoding="utf-8") as log:
        server = subprocess.Popen(
            [
                "uv",
                "run",
                "jupyter",
                "lab",
                "--no-browser",
                "--IdentityProvider.token=",
                "--ServerApp.password=",
                "--ServerApp.ip=127.0.0.1",
                f"--ServerApp.port={port}",
                "--ServerApp.port_retries=0",
                f"--ServerApp.root_dir={tmp_path}",
            ],
            cwd=root,
            stdout=log,
            stderr=subprocess.STDOUT,
            env={
                **os.environ,
                "JUPYTERLAB_SETTINGS_DIR": str(tmp_path / "settings"),
                "JUPYTERLAB_WORKSPACES_DIR": str(tmp_path / "workspaces"),
                "JUPYTER_RUNTIME_DIR": str(tmp_path / "runtime"),
            },
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        try:
            url = f"http://127.0.0.1:{port}"
            for _ in range(200):
                try:
                    urllib.request.urlopen(url + "/api", timeout=1).close()
                    break
                except OSError:
                    if server.poll() is not None:
                        pytest.fail(
                            (tmp_path / "jupyter.log").read_text(encoding="utf-8")
                        )
                    time.sleep(0.1)
            else:
                pytest.fail("JupyterLab server did not start")
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    channel=os.environ.get(
                        "PLOTLAB_BROWSER_CHANNEL",
                        "msedge" if os.name == "nt" else "chromium",
                    ),
                    headless=True,
                )
                browser_page = browser.new_page()
                errors = []
                browser_page.on("pageerror", lambda error: errors.append(str(error)))
                client = None
                try:
                    browser_page.goto(url + "/lab/tree/latest.ipynb")
                    browser_page.locator(".jp-Notebook").wait_for(timeout=60000)
                    browser_page.wait_for_function(
                        "document.body.innerText.includes('Idle')", timeout=30000
                    )
                    connection = next((tmp_path / "runtime").glob("kernel-*.json"))
                    client = BlockingKernelClient(connection_file=str(connection))
                    client.load_connection_file()
                    client.start_channels()
                    client.wait_for_ready(timeout=30)
                    kernel_errors = []

                    def execute(code, *, sentinel=False):
                        mid = client.execute(code, store_history=False)
                        while True:
                            message = client.get_iopub_msg(timeout=30)
                            if message["msg_type"] == "error":
                                kernel_errors.append(message)
                            if (
                                message["parent_header"].get("msg_id") == mid
                                and message["msg_type"] == "status"
                                and message["content"]["execution_state"] == "idle"
                            ):
                                break
                        expected = [
                            m
                            for m in kernel_errors
                            if sentinel
                            and m["parent_header"].get("msg_id") == mid
                            and m["content"].get("evalue") == "PLOTLAB_CAPTURE_CHECK"
                        ]
                        unexpected = [
                            m["content"] for m in kernel_errors if m not in expected
                        ]
                        assert not unexpected, unexpected
                        if sentinel:
                            assert expected, "IOPub error capture was not active"

                    browser_page.get_by_role("menuitem", name="Run", exact=True).click()
                    browser_page.get_by_role(
                        "menuitem", name="Run All Cells", exact=True
                    ).click()
                    browser_page.locator(".plotlab-latest-value").first.wait_for(
                        timeout=45000
                    )
                    yield browser_page, execute
                    execute(
                        "raise RuntimeError('PLOTLAB_CAPTURE_CHECK')", sentinel=True
                    )
                    assert not errors, errors
                finally:
                    if client is not None:
                        client.stop_channels()
                    browser_page.screenshot(
                        path=str(tmp_path / "latestvalue-jupyter.png"), full_page=True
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


def test_jupyterlab_latest_values(lab):
    from playwright.sync_api import expect

    browser_page, execute = lab
    cards = browser_page.locator(".plotlab-latest-value")
    numbers = cards.locator(".plotlab-value-text")
    expect(cards).to_have_count(3)
    expect(numbers).to_have_text(["—", "—", "—"])
    execute(
        "import sys\nassert 'plotly' not in sys.modules\nassert 'marimo' not in sys.modules\nfor value in readouts:\n    value.start()\ndata.append(voltage=0.1, current=0.001, temperature=300.01)"
    )
    expect(numbers).to_have_text(["0.1000", "0.001000", "300.010"])
    execute("voltage.stop()\ndata.append(voltage=0.2, current=0.002, temperature=301)")
    expect(numbers).to_have_text(["0.1000", "0.002000", "301.000"])
    execute("voltage.start()")
    expect(numbers).to_have_text(["0.2000", "0.002000", "301.000"])
    execute(
        "for value in readouts:\n    value.stop()\ndata.append(voltage=0.3, current=0.003, temperature=302)"
    )
    browser_page.wait_for_timeout(800)
    expect(numbers).to_have_text(["0.2000", "0.002000", "301.000"])
    execute("for value in readouts:\n    value.update()")
    expect(numbers).to_have_text(["0.3000", "0.003000", "302.000"])
    execute(
        "data.append(voltage=None, current=float('nan'), temperature=float('inf'))\nfor value in readouts:\n    value.update()"
    )
    browser_page.get_by_role("button", name="Redisplay value", exact=True).click()
    expect(cards).to_have_count(4)
    expect(numbers).to_have_text(["—", "—", "—", "—"])
    execute(
        "data.append(voltage=0.4, current=0.004, temperature=303)\nfor value in readouts:\n    value.update()"
    )
    expect(numbers).to_have_text(["0.4000", "0.004000", "303.000", "0.4000"])
    execute(
        "for value in readouts:\n    assert value.status()['last_error'] is None\n    value.close()"
    )
