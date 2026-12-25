"""Những chỗ nhỏ trên máy."""

import re
import shutil
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap

import shuukatsu
from shuukatsu import ai


@pytest.mark.parametrize(
    "form",
    [
        "![x]({})",
        "![x][1]\n\n[1]: {}",
        "\\![x]({})",
        "<img src='{}'>",  # Qt đã tự bỏ thẻ này
    ],
)
def test_ai_text_cannot_make_the_old_panel_load_files(qapp, tmp_path, form):
    """Ảnh ở //máy-lạ/x.png thì Windows tự gửi mã băm mật khẩu đăng nhập máy tới đó."""
    from shuukatsu.ui.ai_panel import _wrapped

    picture = QPixmap(300, 222)
    picture.fill(Qt.GlobalColor.red)
    picture.save(str(tmp_path / "dummy.png"))
    label = _wrapped(form.format((tmp_path / "dummy.png").as_uri()), markdown=True)
    assert label.heightForWidth(600) < 150


def test_deleted_company_is_gone_from_the_file(store):
    account_id = store.add("dummy", "https://mypage.example.jp", "dummy-login-remains")
    store.add_summary(account_id, "t", "x", "dummy-summary-remains " * 5)
    store.delete(account_id)
    raw = store.path.read_bytes()
    assert b"dummy-login-remains" not in raw and b"dummy-summary-remains" not in raw


@pytest.mark.skipif(sys.platform != "win32", reason="cách tìm lệnh của Windows")
def test_program_in_current_folder_is_not_run(tmp_path, monkeypatch):
    here, real = tmp_path / "here", tmp_path / "real"
    for folder in (here, real):
        folder.mkdir()
        shutil.copy(Path(r"C:\Windows\System32\where.exe"), folder / "agy.exe")
    monkeypatch.chdir(here)
    monkeypatch.setenv("PATH", str(real))
    monkeypatch.delenv("NoDefaultCurrentDirectoryInExePath", raising=False)
    assert Path(ai._program("agy")).parent == real


def test_shell_policy_has_no_gaps():
    page = Path(shuukatsu.__file__).parent / "ui" / "shell" / "index.html"
    policy = re.search(r'Content-Security-Policy" content="([^"]+)"', page.read_text("utf-8"))[1]
    rules = dict(part.strip().split(" ", 1) for part in policy.split(";") if part.strip())
    for name in ("default-src", "base-uri", "form-action"):
        assert rules.get(name) == "'none'"
