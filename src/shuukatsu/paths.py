"""Vị trí dữ liệu. Mọi thứ cá nhân nằm trong ~/.shuukatsu, ngoài thư mục code.

Không đặt trong AppData: app nào được mở từ một app đóng gói kiểu MSIX thì Windows cho nó một bản
AppData riêng, người dùng mở lại bằng cách khác sẽ tưởng mất dữ liệu.
"""

import contextlib
import os
import subprocess
from pathlib import Path

DB_NAME = "shuukatsu.db"


def _new() -> Path:
    return Path.home() / ".shuukatsu"


def _old() -> Path:
    """Chỗ để dữ liệu của những bản đầu tiên, ngay trong thư mục code."""
    return Path(__file__).resolve().parents[2] / "data"


def _still_old() -> bool:
    return (_old() / DB_NAME).exists() and not (_new() / DB_NAME).exists()


def data_dir() -> Path:
    override = os.environ.get("SHUUKATSU_DATA")
    path = Path(override) if override else _old() if _still_old() else _new()
    path.mkdir(parents=True, exist_ok=True)
    return path


def move_old_data() -> None:
    """Chuyển cả thư mục dữ liệu cũ sang chỗ mới bằng một lần đổi tên, nên không có trạng thái dở.

    Không đổi tên được (app bản cũ đang mở, khác ổ đĩa) thì để nguyên: app dùng tiếp chỗ cũ.
    """
    if os.environ.get("SHUUKATSU_DATA") or not _still_old():
        return
    with contextlib.suppress(OSError):
        if _new().exists():
            _new().rmdir()  # chỉ xóa được khi trống
        _old().rename(_new())
        _use_home_permissions(_new())


def _use_home_permissions(folder: Path) -> None:
    """Đổi tên thì Windows giữ quyền của chỗ cũ, nơi mọi tài khoản trên máy đều đọc được.

    Trả về quyền của thư mục cá nhân: chỉ người dùng này, SYSTEM và quản trị máy.
    """
    icacls = Path(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "icacls.exe")
    subprocess.run(
        [str(icacls), str(folder), "/reset", "/Q"],
        capture_output=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
        check=False,
    )


def profile_dir(account_id: int) -> Path:
    return data_dir() / "profiles" / str(account_id)
