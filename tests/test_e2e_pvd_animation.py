import pathlib
import subprocess
import sys
import time
import socket
import urllib.request
import threading
import re
import pytest
from paraview_backend import is_paraview_available

ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]
TEST_DATA_DIR = ROOT_DIR / "test_data"
ANIMATION_PVD = TEST_DATA_DIR / "animation.pvd"


def _free_tcp_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    _, port = sock.getsockname()
    sock.close()
    return port


def _wait_for_http_ready(url, timeout_s=45):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2):
                return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for server at {url}")


def _press_time_slider_key(page, key):
    slider = page.locator("div.v-toolbar__content .v-slider").first
    slider.wait_for(state="visible", timeout=20000)
    slider.evaluate("""(el) => {
            const thumb = el.querySelector("[role='slider']");
            if (thumb) {
                thumb.focus();
            }
        }""")
    page.keyboard.press(key)


@pytest.fixture
def paraview_server():
    if not is_paraview_available():
        pytest.skip("ParaView not available")

    port = _free_tcp_port()
    cmd = [
        sys.executable,
        str(ROOT_DIR / "app.py"),
        "--backend",
        "paraview",
        "--file",
        str(ANIMATION_PVD),
        "--data-directory",
        str(TEST_DATA_DIR),
        "--port",
        str(port),
        "--host",
        "127.0.0.1",
        "--server",
    ]

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        cwd=str(ROOT_DIR),
    )

    def _stream_logs():
        for line in proc.stdout:
            print(f"[server] {line.strip()}")

    threading.Thread(target=_stream_logs, daemon=True).start()

    url = f"http://127.0.0.1:{port}/"
    try:
        _wait_for_http_ready(url)
        yield url
    finally:
        proc.terminate()
        proc.wait()


def test_pvd_animation_state(paraview_server, shared_browser):
    page = shared_browser.new_page()
    try:
        page.on("console", lambda msg: print(f"[browser] {msg.text}"))
        page.goto(paraview_server)

        # Wait for UI to stabilize and ParaView to finish loading the file
        time.sleep(12.0)  # Increased wait time

        # Read current time label from the toolbar: "<time> (<index>/<total>)"
        time_label = page.locator(
            "div.v-toolbar__content div.grey--text.text--darken-2"
        ).first

        # Time-dependent controls must appear for animation.pvd
        page.wait_for_selector(".mdi-play", timeout=20000)
        page.wait_for_selector(
            "div.v-toolbar__content div.grey--text.text--darken-2", timeout=20000
        )

        def get_time_info():
            text = time_label.inner_text().strip()
            match = re.search(r"([+-]?\d+(?:\.\d+)?)\s*\((\d+)/(\d+)\)", text)
            assert match, f"Unexpected time label format: {text!r}"
            return {
                "current_time": float(match.group(1)),
                "time_index_displayed": int(match.group(2)),
                "total_timesteps": int(match.group(3)),
            }

        def wait_for_time_index(expected, expected_time, timeout_s=5):
            deadline = time.time() + timeout_s
            last = None
            while time.time() < deadline:
                last = get_time_info()
                if (
                    last["time_index_displayed"] == expected
                    and last["current_time"] == expected_time
                ):
                    return last
                time.sleep(0.1)
            assert last is not None
            assert last["time_index_displayed"] == expected
            assert last["current_time"] == expected_time

        state = get_time_info()
        print(f"DEBUG Initial Time Label: {state}")

        # Initial state check from rendered UI
        assert state["total_timesteps"] == 4
        assert state["time_index_displayed"] == 1

        # Drive the discrete timestep slider through its keyboard-accessible thumb.
        _press_time_slider_key(page, "ArrowRight")
        wait_for_time_index(2, 1.0)

        _press_time_slider_key(page, "Home")
        wait_for_time_index(1, 0.0)

        _press_time_slider_key(page, "End")
        wait_for_time_index(4, 3.0)
    except Exception as e:
        page.screenshot(path="failure_pvd_animation.png")
        raise e
    finally:
        page.close()
