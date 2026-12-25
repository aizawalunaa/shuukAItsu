"""Chạy app như đang ở một máy khác: tỉ lệ màn hình, cỡ cửa sổ, GPU hỏng, chưa có dữ liệu.

    uv run --with psutil python scripts/try_machine.py OUT --scale 1.5 --size 1280x720
    uv run --with psutil python scripts/try_machine.py OUT --flags "--disable-gpu"
    uv run --with psutil python scripts/try_machine.py OUT --empty

Chụp từng màn hình vào thư mục OUT và in chỗ nào tràn ngang, trang nào trắng. Dữ liệu, mypage và
keyring đều là giả, dùng chung với measure.py.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from measure import Site, seed

SCREENS = ("home", "dashboard", "answers", "person", "register", "settings")
# Khối rộng hơn chỗ của nó mà không phải loại tự cắt bằng dấu ba chấm
WIDE = """JSON.stringify([...document.querySelectorAll("body, #main, #main *, #chat *, .bar *")]
  .filter((e) => e.clientWidth && e.scrollWidth > e.clientWidth + 6
    && !["hidden", "clip"].includes(getComputedStyle(e).overflowX)
    && !e.closest(".clip, svg, select, input"))
  .slice(0, 5).map((e) => `${e.tagName}.${e.className} ${e.scrollWidth}>${e.clientWidth}`))"""


def child(out: Path, size: str, crash: bool, real: bool, quick: bool, safe: bool) -> int:
    import keyring
    import keyring.backend
    from PySide6.QtCore import Qt, QTimer, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWebEngineWidgets import QWebEngineView

    class Memory(keyring.backend.KeyringBackend):
        priority = 1

        def get_password(self, _service, _name):
            return "dummy-secret-77"

        def set_password(self, *_args):
            pass

        def delete_password(self, *_args):
            pass

    keyring.set_keyring(Memory())
    from shuukatsu import __main__ as app

    real_window = app.ShellWindow

    def make(store):
        window = real_window(store)
        if size:
            window.resize(*map(int, size.split("x")))
        window.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, real)
        steps = run(window)

        def advance() -> None:
            wait = next(steps, None)
            if wait is None:
                window.close()
            else:
                QTimer.singleShot(int(wait * 1000), advance)

        QTimer.singleShot(3000, advance)
        return window

    def shoot(window, name: str) -> None:
        # Mặc định Qt tự vẽ lại cửa sổ. --screen thì chụp điểm ảnh thật, kể cả thứ đang nằm đè lên
        window.raise_()
        g = window.geometry()
        # Chụp vùng của cửa sổ trên màn hình. Đưa thẳng winId cho grabWindow thì ra ảnh cũ
        screen_part = (0, g.x(), g.y(), g.width(), g.height())
        picture = window.screen().grabWindow(*screen_part) if real else window.grab()
        picture.save(str(out / f"{name}.png"))
        image = picture.toImage().scaled(64, 64)
        colors = {image.pixel(x, y) for x in range(4, 60) for y in range(4, 60)}
        note = "  <- một màu, có thể là màn hình trắng" if len(colors) < 4 else ""
        page = window.shell.page()
        page.runJavaScript(WIDE, 0, lambda raw: print(f"{name}: {raw}{note}", flush=True))
        page.runJavaScript(
            "document.visibilityState + ' ' + document.hasFocus() + ' ' + shell.dataset.page",
            0,
            lambda raw: print(f"  {raw}", flush=True),
        )

    def run(window):
        screen = QGuiApplication.primaryScreen()
        frame, free = window.frameGeometry(), screen.availableGeometry()
        fits = free.width() >= frame.width() and free.height() >= frame.height()
        print(
            f"tỉ lệ {window.devicePixelRatioF()}, màn hình còn {free.width()}x{free.height()}, "
            f"cửa sổ kể cả viền {frame.width()}x{frame.height()}, "
            f"{'VỪA' if fits else 'TRÀN'}",
            flush=True,
        )
        if crash:
            bomb = QWebEngineView()
            bomb.load(QUrl("chrome://gpucrash"))
            yield 4
        for name in SCREENS[:2] if quick else SCREENS:
            window.show_page(name)
            yield 1.2
            shoot(window, name)
            yield 0.2
        accounts = window._store.accounts()
        if accounts:
            window.show_company(accounts[0].id)
            yield 1.2
            shoot(window, "company")
            window.open_account(accounts[0].id)
            yield 6
            shoot(window, "web")
            print("mypage:", window._current.at_top(), window._current.last_message, flush=True)
            yield 0.3

    app.ShellWindow = make
    sys.argv = ["shuukatsu"] + ["--safe-mode"] * safe
    return app.main()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--scale", default="1")
    parser.add_argument("--size", default="", help="vd 1280x720, trống là để app tự chọn")
    parser.add_argument("--flags", default="", help="cờ thêm cho Chromium")
    parser.add_argument(
        "--env", nargs="*", default=[], help="biến môi trường, vd QT_OPENGL=software"
    )
    parser.add_argument(
        "--folder", default="data", help="tên thư mục dữ liệu, để thử dấu, dấu cách"
    )
    parser.add_argument("--empty", action="store_true", help="máy mới, chưa có dữ liệu")
    parser.add_argument("--safe", action="store_true", help="mở app với --safe-mode")
    parser.add_argument("--crash", action="store_true", help="làm sập tiến trình GPU")
    parser.add_argument("--screen", action="store_true", help="chụp điểm ảnh thật trên màn hình")
    parser.add_argument("--quick", action="store_true", help="chỉ trang đầu, Dashboard và mypage")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.child:
        return child(args.out, args.size, args.crash, args.screen, args.quick, args.safe)

    site = Site()
    with tempfile.TemporaryDirectory(prefix="shuukatsu-thu-", ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp, args.folder)
        if not args.empty:
            seed(folder)
        env = os.environ | dict(pair.split("=", 1) for pair in args.env)
        env |= {
            "SHUUKATSU_DATA": str(folder),
            "QT_SCALE_FACTOR": args.scale,
            "QTWEBENGINE_CHROMIUM_FLAGS": (
                f'--host-resolver-rules="MAP * 127.0.0.1:{site.port}" '
                f"--ignore-certificate-errors-spki-list={site.spki} {args.flags}"
            ),
        }
        command = [sys.executable, __file__, str(args.out), "--child", "--size", args.size]
        command += ["--crash"] * args.crash + ["--screen"] * args.screen
        command += ["--quick"] * args.quick + ["--safe"] * args.safe
        result = subprocess.run(
            command, env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=90
        )
        print(result.stdout, end="")
        errors = [line for line in result.stderr.splitlines() if line.strip()]
        print(
            json.dumps(errors[:6], ensure_ascii=False, indent=1) if errors else "không có lỗi in ra"
        )
        print("mã thoát", result.returncode)
        for log in (folder / "logs").glob("*.jsonl"):
            print(log.name, log.read_text(encoding="utf-8")[:1000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
