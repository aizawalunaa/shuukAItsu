"""Thử bản đóng gói như ở máy mới, không cần Windows Sandbox.

    uv run python scripts/try_build.py OUT        cần chạy scripts/build.py trước

Giải nén file zip vào một thư mục tạm tên có dấu cách, tiếng Việt, tiếng Nhật rồi chạy exe trong đó:
PATH chỉ còn của Windows (không Python, không uv, không lệnh AI), thư mục người dùng là thư mục
trống, mypage giả. Điều khiển app qua cổng gỡ lỗi của Chromium, ảnh chụp để ở OUT.

Vẫn dùng Credential Manager thật, nên công ty mẫu mang số rất lớn, không ai có mật khẩu ở số đó.
Không thay được máy sạch: thư viện hệ thống, driver và font vẫn là của máy này.
"""

import argparse
import base64
import ctypes
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from ctypes import wintypes
from pathlib import Path

from measure import Site
from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtWebSockets import QWebSocket

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_ID = 900001
WM_CLOSE = 0x10


class Page:
    """Một trang trong app, nói chuyện bằng giao thức DevTools."""

    def __init__(self, address: str):
        self._answers: dict[int, dict] = {}
        self._count = 0
        self._socket = QWebSocket()
        self._socket.textMessageReceived.connect(self._on_message)
        self._socket.open(QUrl(address))
        until(self._socket.isValid, "nối vào trang")

    def _on_message(self, raw: str) -> None:
        answer = json.loads(raw)
        if "id" in answer:
            self._answers[answer["id"]] = answer

    def _call(self, method: str, **params: object) -> dict:
        self._count += 1
        number = self._count
        self._socket.sendTextMessage(json.dumps({"id": number, "method": method, "params": params}))
        until(lambda: number in self._answers, method)
        return self._answers.pop(number).get("result", {})

    def js(self, code: str) -> object:
        return self._call("Runtime.evaluate", expression=code)["result"].get("value")

    def see(self, code: str) -> None:
        until(lambda: self.js(code), code)

    def shoot(self, path: Path) -> None:
        path.write_bytes(base64.b64decode(self._call("Page.captureScreenshot")["data"]))


def until(ready, what: str, seconds: float = 25) -> None:
    end = time.monotonic() + seconds
    while not ready():
        if time.monotonic() > end:
            raise TimeoutError(what)
        QCoreApplication.processEvents()
        time.sleep(0.01)


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def windows_of(pid: int) -> list[int]:
    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def look(handle, _):
        owner = wintypes.DWORD()
        ctypes.windll.user32.GetWindowThreadProcessId(handle, ctypes.byref(owner))
        if owner.value == pid and ctypes.windll.user32.IsWindowVisible(handle):
            found.append(handle)
        return True

    ctypes.windll.user32.EnumWindows(look, 0)
    return found


class App:
    def __init__(self, exe: Path, home: Path, site: Site, *flags: str):
        self.port, self.home = free_port(), home
        windows = os.environ["SystemRoot"]
        keep = ("SystemRoot", "SystemDrive", "TEMP", "TMP", "ComSpec", "NUMBER_OF_PROCESSORS")
        env = {name: os.environ[name] for name in keep if name in os.environ}
        env |= {
            "PATH": rf"{windows}\System32;{windows}",
            "USERPROFILE": str(home),
            "APPDATA": str(home / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(home / "AppData" / "Local"),
            "QTWEBENGINE_REMOTE_DEBUGGING": str(self.port),
            "QTWEBENGINE_CHROMIUM_FLAGS": (
                f'--host-resolver-rules="MAP *.example.jp 127.0.0.1:{site.port}" '
                f"--ignore-certificate-errors-spki-list={site.spki} --remote-allow-origins=*"
            ),
        }
        begun = time.monotonic()
        self.process = subprocess.Popen([str(exe), *flags], env=env, cwd=home)
        self.shell = self.page("index.html")
        self.shell.see("typeof store === 'object' && !!document.querySelector('#main .page')")
        self.seconds = time.monotonic() - begun

    def page(self, part: str) -> Page:
        found: list[str] = []

        def look() -> bool:
            if self.process.poll() is not None:
                raise RuntimeError(f"app đã tắt, mã {self.process.returncode}")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json", timeout=0.2) as r:
                    pages = json.load(r)
            except OSError:
                return False
            found[:] = [p["webSocketDebuggerUrl"] for p in pages if part in p["url"]]
            return bool(found)

        until(look, f"trang {part}")
        return Page(found[0])

    def close(self) -> None:
        for handle in windows_of(self.process.pid):
            ctypes.windll.user32.PostMessageW(handle, WM_CLOSE, 0, 0)
        code = self.process.wait(20)
        data = self.home / ".shuukatsu"
        say(code == 0, f"đóng app, mã thoát {code}")
        say(not (data / "running").exists(), "không để lại dấu tắt đột ngột")
        log = data / "logs" / "events.jsonl"
        text = log.read_text(encoding="utf-8") if log.exists() else ""
        bad = [kind for kind in ("crash", "error") if f'"kind": "{kind}"' in text]
        say(not bad, "không có lỗi nào trong log chẩn đoán")

    def kill(self) -> None:
        if self.process.poll() is None:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(self.process.pid)], capture_output=True
            )


failures = 0


def say(good: bool, what: str) -> None:
    global failures
    failures += not good
    print("ĐƯỢC " if good else "HỎNG ", what, flush=True)


def sample(home: Path) -> None:
    """Một công ty mẫu, như vừa lấy dữ liệu từ máy cũ sang."""
    with sqlite3.connect(home / ".shuukatsu" / "shuukatsu.db") as db:
        db.execute(
            "INSERT INTO accounts (id, name, url, login_id) VALUES (?, ?, ?, ?)",
            (SAMPLE_ID, "株式会社サンプル", "https://c1.example.jp/", "dummy-id-77"),
        )
    db.close()


def first_run(exe: Path, home: Path, site: Site, out: Path) -> None:
    app = App(exe, home, site)
    try:
        say(True, f"máy mới: mở được sau {app.seconds:.1f} giây")
        say(app.shell.js("document.querySelectorAll('#main .pref').length") == 3, "có đủ ba bước")
        app.shell.see("!!document.querySelector('#form-box[open] .points')")
        app.shell.js("document.querySelector('[data-key=form-save]').click()")
        app.shell.see("!document.getElementById('form-box').open")
        until((home / ".shuukatsu" / "diagnostics.json").exists, "bật chẩn đoán")
        app.shell.js("document.querySelector('[data-key=setup-ai]').click()")
        app.shell.see("!!document.querySelector('#main .pref-note')")
        print("      Thử AI:", app.shell.js("document.querySelector('.pref-note').innerText"))
        app.shell.shoot(out / "moi.png")
        app.close()
    finally:
        app.kill()


def with_company(exe: Path, home: Path, site: Site, out: Path, *flags: str) -> None:
    name = flags[0].strip("-") if flags else "thuong"
    app = App(exe, home, site, *flags)
    try:
        say(True, f"{name}: mở được sau {app.seconds:.1f} giây")
        key = f"[data-key=password-{SAMPLE_ID}]"
        say(
            bool(app.shell.js(f"!!document.querySelector('{key}')")),
            "đọc được Credential Manager, báo đúng công ty còn thiếu mật khẩu",
        )
        app.shell.shoot(out / f"{name}.png")
        app.shell.js(f"call('mypage', {SAMPLE_ID})")
        web = app.page("c1.example.jp")
        web.see("document.title === 'ログイン' && document.readyState === 'complete'")
        say(True, "mở được mypage mẫu")
        web.shoot(out / f"{name}-mypage.png")
        app.close()
    finally:
        app.kill()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    QCoreApplication(sys.argv)
    packed = max((ROOT / "dist").glob("shuukatsu-*.zip"), key=lambda p: p.stat().st_mtime)
    site = Site()
    with tempfile.TemporaryDirectory(prefix="shuukatsu-thu-", ignore_cleanup_errors=True) as tmp:
        place, home = Path(tmp, "Thư mục mới アプリ"), Path(tmp, "người dùng 太郎")
        home.mkdir()
        with zipfile.ZipFile(packed) as archive:
            archive.extractall(place)
        exe = place / "shuukatsu" / "shuukatsu.exe"
        first_run(exe, home, site, out)
        sample(home)
        with_company(exe, home, site, out)
        with_company(exe, home, site, out, "--safe-mode")
    print("HỎNG" if failures else "TẤT CẢ ĐƯỢC", failures or "")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
