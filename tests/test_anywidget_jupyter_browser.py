"""Exercise the copyable cells in a real JupyterLab frontend (opt-in)."""

import csv
import io
import json
import os
import re
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("PLOTLAB_BROWSER_TESTS") != "1", reason="browser opt-in"
)


@pytest.mark.parametrize("public_api", [False, True])
def test_jupyterlab_two_widgets(tmp_path, public_api):
    import nbformat
    from jupyter_client import BlockingKernelClient
    from playwright.sync_api import expect, sync_playwright

    root = Path(__file__).resolve().parents[1]
    source = (root / "notebooks/anywidget_jupyter.py").read_text(encoding="utf-8")
    setup = source.split("# %% 2.")[0]
    if public_api:
        setup = (
            (root / "notebooks/realtimeplot_jupyter.py")
            .read_text(encoding="utf-8")
            .split("# %% 2.")[0]
        )
        setup += """
class WidgetDemo:
    def __init__(self, csv_path):
        self.measurement = MockMeasurement(csv_path)
        self.data = self.measurement.data
        self.figures = (RealtimePlot(self.data, x="time", y="voltage"), RealtimePlot(self.data, x="voltage", y="current"))
    def start(self):
        for plot in self.figures: plot.start()
        self.measurement.start()
    def set_enabled(self, index, enabled):
        if enabled: self.figures[index].start()
        else: self.figures[index].stop()
    def stop(self):
        self.measurement.stop()
        for plot in self.figures: plot.stop()
"""
    # The copied controller is unchanged. Buttons just let the browser exercise it.
    controls = f"""
import ipywidgets as widgets
from IPython.display import display
demo = WidgetDemo(csv_path={str(tmp_path / "jupyter.csv")!r})
display(*demo.figures)
pause = widgets.Button(description='Pause first')
resume = widgets.Button(description='Resume first')
stop = widgets.Button(description='Stop acquisition')
count = widgets.Label(value='Samples: pending')
pause.on_click(lambda _: demo.set_enabled(0, False))
resume.on_click(lambda _: demo.set_enabled(0, True))
def stop_demo(_):
    demo.stop()
    count.value = f"Samples: {{len(demo.data)}}"
stop.on_click(stop_demo)
display(pause, resume, stop, count)
demo.start()
"""
    if public_api:
        controls = controls.replace(
            "display(*demo.figures)", "for plot in demo.figures: plot.show()"
        )
        controls += """
redisplay = widgets.Button(description="Redisplay plots")
redisplay_output = widgets.Output()
def redisplay_plots(_):
    with redisplay_output:
        for plot in demo.figures: plot.show()
redisplay.on_click(redisplay_plots)
display(redisplay, redisplay_output)
"""
    probe_source = (
        (root / "notebooks/anywidget_uid_probe.py")
        .read_text(encoding="utf-8")
        .split("# %% 2.")[0]
    )
    probe_controls = """
comparison = UidComparison(frontend='jupyterlab')
probes = [comparison.counter if case == 'counter' else comparison.seeded if case == 'seeded-one' else UidProbe(case) for case in UidProbe.CASES]
for probe in probes:
    display(*probe.widgets)
update_probes = widgets.Button(description='Update probes')
report_probes = widgets.Button(description='Report probes')
probe_report = widgets.Label(value='Probe report: pending')
comparison_report = widgets.Label(value='Comparison report: pending')
def update_all(_):
    for probe in probes:
        probe.update()
def report_all(_):
    comparison.capture('after_update' if comparison.counter.updates else 'initial')
    comparison_report.value = 'Comparison report: ' + json.dumps(comparison.report())
    probe_report.value = 'Probe report: ' + json.dumps([p.report('jupyterlab') for p in probes])
update_probes.on_click(update_all)
report_probes.on_click(report_all)
display(update_probes, report_probes, probe_report, comparison_report)
"""
    notebook = nbformat.v4.new_notebook(
        cells=[
            nbformat.v4.new_code_cell(cell)
            for cell in (setup, controls, probe_source, probe_controls)
        ],
        metadata={
            "kernelspec": {
                "display_name": "Python 3 (ipykernel)",
                "language": "python",
                "name": "python3",
            }
        },
    )
    nbformat.write(notebook, tmp_path / "widgets.ipynb")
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
                page = browser.new_page(viewport={"width": 1400, "height": 1800})
                frontend_errors = []
                page.on("pageerror", lambda error: frontend_errors.append(str(error)))
                client = None
                try:
                    page.goto(url + "/lab/tree/widgets.ipynb")
                    page.locator(".jp-Notebook").wait_for(timeout=60000)
                    page.wait_for_function(
                        "() => document.body.innerText.includes('Idle')", timeout=30000
                    )
                    connection_file = next((tmp_path / "runtime").glob("kernel-*.json"))
                    client = BlockingKernelClient(connection_file=str(connection_file))
                    client.load_connection_file()
                    client.start_channels()
                    client.wait_for_ready(timeout=30)
                    page.get_by_role("menuitem", name="Run", exact=True).click()
                    page.get_by_role(
                        "menuitem", name="Run All Cells", exact=True
                    ).click()
                    # Some Lab settings ask for a kernel only on first execution.
                    page.wait_for_function(
                        """() => document.querySelector('.jp-OutputArea-output') ||
                        [...document.querySelectorAll('button')].some(b => b.textContent.trim() === 'Select')""",
                        timeout=30000,
                    )
                    select = page.get_by_role("button", name="Select", exact=True)
                    if select.is_visible():
                        select.click()
                    plots = page.locator(".js-plotly-plot")
                    page.wait_for_function(
                        """() => {
                        const p = [...document.querySelectorAll('.js-plotly-plot')];
                        return p.length === 8 && p.slice(0, 2).every(g => g.data?.[0]?.x?.length > 10);
                    }""",
                        timeout=60000,
                    )

                    def sequence(index):
                        return plots.nth(index).evaluate(
                            "p => p.data[0].customdata.at(-1)"
                        )

                    first = sequence(0)
                    second = sequence(1)
                    if public_api:
                        plots.first.locator('[data-title="Zoom in"]').evaluate(
                            "button => button.click()"
                        )
                        page.wait_for_timeout(300)
                        assert (
                            plots.first.evaluate("p => p._fullLayout.xaxis.autorange")
                            is False
                        )
                        zoom = plots.first.evaluate("p => p._fullLayout.xaxis.range")
                    page.wait_for_timeout(800)
                    assert sequence(0) > first and sequence(1) > second
                    if public_api:
                        assert (
                            plots.first.evaluate("p => p._fullLayout.xaxis.range")
                            == zoom
                        )
                    page.get_by_role("button", name="Pause first", exact=True).click()
                    page.wait_for_timeout(400)
                    frozen, second = sequence(0), sequence(1)
                    page.wait_for_timeout(800)
                    assert sequence(0) == frozen and sequence(1) > second
                    page.get_by_role("button", name="Resume first", exact=True).click()
                    page.wait_for_timeout(600)
                    assert sequence(0) > frozen
                    page.get_by_role(
                        "button", name="Stop acquisition", exact=True
                    ).click()
                    page.get_by_text("Samples: pending", exact=True).wait_for(
                        state="hidden"
                    )
                    samples = int(
                        page.get_by_text(re.compile(r"^Samples: \d+$"))
                        .inner_text()
                        .split()[-1]
                    )
                    lines = (
                        next(tmp_path.glob("jupyter_*.csv"))
                        .read_text(encoding="utf-8")
                        .splitlines(keepends=True)
                    )
                    while lines and lines[0].startswith("# "):
                        lines.pop(0)
                    assert (
                        len(list(csv.reader(io.StringIO("".join(lines))))) - 1
                        == samples
                    )
                    # Test both directions without a measurement worker or Dataset.
                    page.get_by_role("button", name="Counter: 0", exact=True).click()
                    page.get_by_role("button", name="Counter: 1", exact=True).wait_for()
                    page.get_by_role("button", name="Report probes", exact=True).click()
                    comparison_label = page.get_by_text(
                        re.compile(r"^Comparison report: \{")
                    )
                    comparison_label.wait_for()
                    initial_comparison = json.loads(
                        comparison_label.inner_text().removeprefix(
                            "Comparison report: "
                        )
                    )
                    assert all(
                        r["status"] == "no_error_observed"
                        for r in initial_comparison["phases"]["initial"].values()
                    )
                    page.get_by_role("button", name="Update probes", exact=True).click()
                    page.get_by_role("button", name="Counter: 2", exact=True).wait_for()
                    page.wait_for_function("""() => [...document.querySelectorAll('.js-plotly-plot')]
                        .slice(2).every(p => p.data?.[0]?.x?.length === 3)""")
                    page.get_by_role("button", name="Report probes", exact=True).click()
                    report_label = page.get_by_text(re.compile(r"^Probe report: \["))
                    report_label.wait_for()
                    expect(comparison_label).to_contain_text('"after_update"')
                    expect(report_label).to_contain_text('"updates": 1')
                    reports = json.loads(
                        report_label.inner_text().removeprefix("Probe report: ")
                    )
                    comparison_result = json.loads(
                        comparison_label.inner_text().removeprefix(
                            "Comparison report: "
                        )
                    )
                    assert all(
                        r["status"] == "no_error_observed"
                        for r in comparison_result["phases"]["after_update"].values()
                    )
                    (tmp_path / "uid-comparison.json").write_text(
                        json.dumps(comparison_result, indent=2), encoding="utf-8"
                    )
                    (tmp_path / "uid-probes.json").write_text(
                        json.dumps(reports, indent=2), encoding="utf-8"
                    )
                    assert reports[0]["counter_value"] == 2
                    assert reports[0]["counter_received"] > 0
                    assert reports[0]["status"] == "no_error_observed"
                    for report in reports[1:]:
                        assert report["status"] == "no_error_observed", report
                        assert report["updates"] == 1
                        assert all(
                            not f["missing_uid"] and not f["errors"]
                            for f in report["figures"]
                        )

                    if public_api:
                        page.get_by_role(
                            "button", name="Redisplay plots", exact=True
                        ).click()
                        expect(plots).to_have_count(10)
                        page.wait_for_function("""() => {
                            const p = [...document.querySelectorAll('.js-plotly-plot')];
                            return p[2]?.data?.[0]?.customdata?.at(-1) === p[0]?.data?.[0]?.customdata?.at(-1)
                                && p[3]?.data?.[0]?.customdata?.at(-1) === p[1]?.data?.[0]?.customdata?.at(-1);
                        }""")

                    # A deliberate error proves that the IOPub subscriber is live.
                    # Other error messages include asynchronous comm/trait callbacks.
                    check_id = client.execute(
                        "raise RuntimeError('PLOTLAB_IOPUB_CAPTURE_CHECK')",
                        store_history=False,
                    )
                    captured = []
                    while True:
                        message = client.get_iopub_msg(timeout=15)
                        if message["msg_type"] == "error":
                            captured.append(message)
                        if (
                            message["parent_header"].get("msg_id") == check_id
                            and message["msg_type"] == "status"
                            and message["content"]["execution_state"] == "idle"
                        ):
                            break
                    unexpected = [
                        m["content"]
                        for m in captured
                        if m["parent_header"].get("msg_id") != check_id
                    ]
                    (tmp_path / "kernel-errors.json").write_text(
                        json.dumps(unexpected, indent=2), encoding="utf-8"
                    )
                    assert any(
                        m["content"].get("evalue") == "PLOTLAB_IOPUB_CAPTURE_CHECK"
                        for m in captured
                    )
                    assert not unexpected, unexpected
                    assert not frontend_errors, frontend_errors
                finally:
                    if client is not None:
                        client.stop_channels()
                    page.screenshot(
                        path=str(tmp_path / "jupyter-widgets.png"), full_page=True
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
