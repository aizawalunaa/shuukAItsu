"""App tắt đột ngột: có dấu vết, lần sau hỏi mở an toàn."""

import os
import subprocess
import sys

import pytest

from shuukatsu import diagnostics, recovery

FAKE = """
import os, sys
from types import SimpleNamespace as Fake
import shuukatsu.__main__ as m
from shuukatsu import recovery
sys.argv = ["shuukatsu", *sys.argv[1:]]
answer = os.environ["ANSWER"] == "1"
m._ask_safe_mode = lambda: (print("hoi"), answer)[1]
def make(_store):
    print("software" if os.environ.get("QT_QUICK_BACKEND") == "software" else "gpu")
    print("--disable-gpu" in os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", ""))
    return Fake(show=lambda: None, crashed=Fake(emit=print), setWindowTitle=lambda _t: None)
m.ShellWindow = make
die = os.environ.get("DIE") == "1"
m.QApplication.exec = lambda *_: os._exit(3) if die else 0
sys.stdout.reconfigure(line_buffering=True)
sys.exit(m.main())
"""


def run(*args, answer="0", die=False):
    env = {k: v for k, v in os.environ.items() if k != "QTWEBENGINE_CHROMIUM_FLAGS"}
    env |= {"ANSWER": answer, "DIE": "1" if die else "0"}
    done = subprocess.run(
        [sys.executable, "-c", FAKE, *args], capture_output=True, text=True, env=env, timeout=60
    )
    assert done.returncode == (3 if die else 0), done.stderr
    return done.stdout.split()


def test_asks_only_after_a_sudden_end(data):
    assert run() == ["gpu", "False"]
    assert run(die=True) == ["gpu", "False"]
    assert run(answer="1") == ["hoi", "software", "True"]
    assert run() == ["gpu", "False"]  # lần rồi đóng bình thường nên không hỏi nữa
    assert not (data / "logs").exists()  # chẩn đoán đang tắt


def test_sudden_end_is_recorded_when_diagnostics_is_on(data):
    diagnostics.turn(True)
    run(die=True)
    assert diagnostics.events() == []
    run()
    run()
    assert [e.code for e in diagnostics.events()] == [diagnostics.Code.SUDDEN_END]


def test_safe_mode_flag():
    assert run("--safe-mode") == ["software", "True"]


def test_native_crash_leaves_only_the_marker(data):
    """Không ghi vị trí lỗi tầng thấp: faulthandler ghi thẳng đường dẫn có tên user."""
    crash = "from shuukatsu import recovery; recovery.begin(); import faulthandler; "
    crash += "faulthandler._sigsegv()"
    done = subprocess.run([sys.executable, "-c", crash], capture_output=True, timeout=60)
    assert done.returncode != 0
    assert [(f.name, f.stat().st_size) for f in data.iterdir()] == [("running", 0)]
    assert recovery.begin()
    recovery.end()


@pytest.mark.parametrize("scale", ["1", "3"])
def test_window_fits_a_small_screen(scale):
    """Màn hình ảo của Qt là 800x800, phóng to 3 lần thì còn 266 điểm."""
    code = """
import keyring
from keyring.backends import null
keyring.set_keyring(null.Keyring())
from PySide6.QtWidgets import QApplication
from shuukatsu.paths import data_dir
from shuukatsu.store import Store
from shuukatsu.ui.shell_window import ShellWindow
app = QApplication([])
store = Store(data_dir() / "t.db")
w = ShellWindow(store); w.show(); app.processEvents()
free, frame = w.screen().availableGeometry(), w.frameGeometry()
print(free.contains(frame), free, frame)
w.close(); app.processEvents(); store.close()
"""
    env = os.environ | {"QT_SCALE_FACTOR": scale}
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=60
    )
    assert done.stdout.startswith("True"), done.stdout + done.stderr[-2000:]
