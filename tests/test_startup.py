"""Mở app thì ra giao diện nào."""

import subprocess
import sys

import pytest

CODE = """
import sys
from types import SimpleNamespace as Fake
import shuukatsu.__main__ as m
import shuukatsu.ui.main_window as old
sys.argv = ["shuukatsu", *sys.argv[1:]]
def window(name):
    def make(_store):
        print(name)
        return Fake(show=lambda: None, crashed=Fake(emit=print))
    return make
old.MainWindow, m.ShellWindow = window("cu"), window("moi")
m.QApplication.exec = lambda *_: 0
sys.exit(m.main())
"""


@pytest.mark.parametrize(("args", "look"), [([], "moi"), (["--moi"], "moi"), (["--cu"], "cu")])
def test_which_look_opens(args, look):
    done = subprocess.run(
        [sys.executable, "-c", CODE, *args], capture_output=True, text=True, timeout=60
    )
    assert (done.returncode, done.stdout.split()) == (0, [look]), done.stderr


def test_opening_does_not_load_excel_or_the_old_look():
    """Hai thứ này nặng và ít dùng, nạp lúc mở thì app hiện chậm hơn."""
    code = (
        "import sys, shuukatsu.__main__;"
        "print([m for m in ('openpyxl', 'shuukatsu.ui.main_window') if m in sys.modules])"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert done.stdout.strip() == "[]", done.stderr


def test_broken_install_is_told(monkeypatch):
    from shuukatsu import launch

    said = []
    monkeypatch.setattr(launch, "tell", said.append)
    monkeypatch.setitem(sys.modules, "shuukatsu.__main__", None)  # import sẽ báo lỗi
    assert launch.run() == 1 and "Không mở được app" in said[0]
