"""Tài khoản khác trên máy không được sửa code mà app chạy bằng quyền người dùng này."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

import shuukatsu

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="quyền kiểu Windows")

ROOT = Path(__file__).resolve().parents[2]
EVERYONE_LIKE = {
    "S-1-1-0": "Everyone",
    "S-1-5-11": "Authenticated Users",
    "S-1-5-32-545": "Users",
}
WRITE = 0x2 | 0x4 | 0x40000 | 0x80000  # ghi, thêm, đổi quyền, đổi chủ
LIST = """$ErrorActionPreference='Stop'
(Get-Acl -LiteralPath $env:DUMMY_TARGET).Access | Where-Object AccessControlType -eq 'Allow' |
ForEach-Object {
  $sid = $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier])
  "$sid $([int]$_.FileSystemRights)"
}"""


@pytest.fixture
def writers(monkeypatch):
    def writers(target: Path) -> set[str]:
        monkeypatch.setenv("DUMMY_TARGET", str(target))
        done = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", LIST],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        rights = [line.split() for line in done.stdout.splitlines() if line.strip()]
        assert rights, "phải đọc được quyền"
        found = {sid for sid, mask in rights if int(mask) & WRITE}
        return {EVERYONE_LIKE[sid] for sid in found if sid in EVERYONE_LIKE}

    return writers


@pytest.mark.parametrize("what", ["code", "python"])
def test_other_accounts_cannot_change_what_the_app_runs(what, writers):
    target = Path(shuukatsu.__file__).parent if what == "code" else Path(sys.executable).parent
    found = writers(target)
    assert not found, f"{found} sửa được thư mục {what}: chạy scripts/protect_folder.py"


def test_protect_and_undo(tmp_path, writers):
    spec = importlib.util.spec_from_file_location("protect", ROOT / "scripts/protect_folder.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    parent = tmp_path / "chỗ chung"
    folder = parent / "project"
    (folder / "src").mkdir(parents=True)
    old = folder / "src" / "old.py"
    old.write_text("x = 1", encoding="utf-8")
    tool._run("icacls.exe", str(parent), "/grant", "*S-1-5-11:(OI)(CI)M", "/Q")
    assert writers(old) == {"Authenticated Users"}
    tool.protect(folder)
    assert writers(folder) == writers(old) == set()
    old.write_text("x = 2", encoding="utf-8")
    (folder / "new.py").write_text("y = 1", encoding="utf-8")
    assert writers(folder / "new.py") == set()
    tool.undo(folder)
    assert writers(old) == {"Authenticated Users"}
    assert old.read_text(encoding="utf-8") == "x = 2"
