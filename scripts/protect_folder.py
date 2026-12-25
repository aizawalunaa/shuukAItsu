"""Chỉ cho người dùng này, SYSTEM và quản trị máy sửa thư mục project.

    uv run python scripts/protect_folder.py            siết quyền thư mục project
    uv run python scripts/protect_folder.py --undo     trả về quyền của thư mục cha

Thư mục nằm ngoài C:\\Users thì Windows cho mọi tài khoản trên máy sửa file trong đó. App chạy code
ở đây bằng quyền của người dùng, nên ai sửa được code là lấy được mật khẩu. Chạy một lần cho mỗi
bản clone, không cần quyền admin, không đụng thư mục nào khác.
"""

import argparse
import csv
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SYSTEM32 = Path(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
KEEP = ("S-1-5-18", "S-1-5-32-544")  # SYSTEM, Administrators


def _run(program: str, *args: str) -> str:
    done = subprocess.run(
        [str(SYSTEM32 / program), *args], capture_output=True, encoding="utf-8", errors="replace"
    )
    if done.returncode:
        raise SystemExit(f"{program} báo lỗi {done.returncode}: {done.stdout}{done.stderr}")
    return done.stdout


def protect(folder: Path) -> None:
    me = next(csv.reader([_run("whoami.exe", "/user", "/fo", "csv", "/nh").strip()]))[1]
    grants = [f"*{sid}:(OI)(CI)F" for sid in (me, *KEEP)]
    # Cấp quyền cho mình xong mới bỏ quyền thừa kế, để không lúc nào tự khóa mình ở ngoài
    _run("icacls.exe", str(folder), "/grant:r", *grants, "/Q")
    _run("icacls.exe", str(folder), "/inheritance:r", "/Q")


def undo(folder: Path) -> None:
    _run("icacls.exe", str(folder), "/reset", "/Q")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # codepage 932 không có chữ Việt
    parser = argparse.ArgumentParser()
    parser.add_argument("--undo", action="store_true")
    if parser.parse_args().undo:
        undo(ROOT)
        print(f"Đã trả quyền cũ cho {ROOT}")
    else:
        protect(ROOT)
        print(f"Từ giờ chỉ bạn và quản trị máy sửa được {ROOT}")
