"""Đóng gói app thành thư mục chạy được trên máy không có Python.

    uv run --group build python scripts/build.py

Ra `dist/shuukatsu/shuukatsu.exe` và `dist/shuukatsu-<phiên bản>-win64.zip`. Mang file zip sang máy
khác, giải nén rồi bấm đúp shuukatsu.exe. Dữ liệu và mật khẩu không nằm trong đó.
"""

import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST, WORK = ROOT / "dist", ROOT / "build"
APP = DIST / "shuukatsu"
PARTS = APP / "_internal"
MB = 1024 * 1024

# Có trong Qt nhưng app không dùng: gỡ lỗi Chromium và chữ giao diện của các ngôn ngữ khác
KEEP_LANGUAGES = {"en-US.pak", "ja.pak", "vi.pak"}
# Không bao giờ được lọt vào bản mang đi
PRIVATE = {".xlsx", ".xls", ".xlsm", ".csv", ".db", ".sqlite", ".sqlite3", ".log", ".env"}
NEEDED = [
    "shuukatsu/login_page.js",
    "shuukatsu/mailbox.js",
    "shuukatsu/register_page.js",
    "shuukatsu/outline.js",
    "shuukatsu/agent.js",
    "shuukatsu/prompts/tom_tat.v6.md",
    "shuukatsu/prompts/tom_tat.v6.json",
    "shuukatsu/prompts/hoi.v3.md",
    "shuukatsu/prompts/hoi.v3.json",
    "shuukatsu/prompts/es.v3.md",
    "shuukatsu/prompts/es.v3.json",
    "shuukatsu/prompts/thao_tac.v3.md",
    "shuukatsu/prompts/thao_tac.v3.json",
    "shuukatsu/prompts/thu.v1.md",
    "shuukatsu/locale/en.json",
    "shuukatsu/locale/ja.json",
    "shuukatsu/ui/shell/index.html",
    "shuukatsu/ui/shell/tokens.css",
    "PySide6/QtWebEngineProcess.exe",
    "PySide6/opengl32sw.dll",  # vẽ bằng phần mềm khi máy không có driver
]


def freeze() -> None:
    subprocess.run(
        [
            sys.executable, "-m", "PyInstaller", str(ROOT / "scripts" / "app_entry.py"),
            "--name", "shuukatsu", "--onedir", "--windowed", "--noconfirm",
            "--log-level", "WARN",
            "--paths", str(ROOT / "src"),
            "--collect-data", "shuukatsu",
            "--distpath", str(DIST), "--workpath", str(WORK), "--specpath", str(WORK),
        ],
        check=True,
        cwd=ROOT,
        env=os.environ | {"PYTHONUTF8": "1"},
    )  # fmt: skip


def slim() -> None:
    """Chỉ xóa trong thư mục vừa tạo ra."""
    for path in PARTS.rglob("*.pak"):
        if path.parent.name == "qtwebengine_locales" and path.name not in KEEP_LANGUAGES:
            path.unlink()
        elif "devtools" in path.name or ".debug." in path.name:
            path.unlink()


def check() -> list[str]:
    """Những chỗ sai của bản vừa đóng gói. Trống là ổn."""
    files = [p for p in APP.rglob("*") if p.is_file()]
    wrong = [f"thiếu {name}" for name in NEEDED if not (PARTS / name).exists()]
    for path in files:
        if path.suffix.lower() in PRIVATE:
            wrong.append(f"có file dữ liệu: {path.relative_to(APP)}")
    # Tên user Windows nằm trong đường dẫn lúc build thì không được đi theo app
    home = Path.home()
    marks = [str(home).lower(), home.as_posix().lower()]
    marks = [form for text in marks for form in (text.encode(), text.encode("utf-16-le"))]
    for path in files:
        content = path.read_bytes().lower()
        if any(mark in content for mark in marks):
            wrong.append(f"có đường dẫn của máy này: {path.relative_to(APP)}")
    return wrong


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    freeze()
    slim()
    if wrong := check():
        print("BẢN ĐÓNG GÓI CHƯA DÙNG ĐƯỢC:", *wrong, sep="\n  - ")
        return 1
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    name = DIST / f"shuukatsu-{version['version']}-win64"
    packed = Path(shutil.make_archive(str(name), "zip", DIST, "shuukatsu"))
    size = sum(p.stat().st_size for p in APP.rglob("*") if p.is_file())
    print(f"{APP}: {size / MB:.0f} MB")
    print(f"{packed}: {packed.stat().st_size / MB:.0f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
