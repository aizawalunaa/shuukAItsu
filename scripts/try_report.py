"""Thử luồng báo lỗi với một adapter cố ý làm hỏng.

    uv run python scripts/try_report.py              mở app, bạn tự bấm
    uv run python scripts/try_report.py --shoot OUT  tự bấm, chụp vào OUT, in bản xem trước

Dữ liệu, mypage, mật khẩu đều là giả: thư mục dữ liệu tạm, trang AXOL trong tests/fixtures, mọi tên
miền trỏ về máy này. Với --shoot thì cả trình duyệt cũng là giả, chỉ in địa chỉ app định mở.
"""

import argparse
import os
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

from measure import Site

PAGE = Path(__file__).parents[1] / "tests" / "fixtures" / "login" / "axol.html"
URL = "https://axol.jp/zw/s/dummy_28/mypage/login"
NAME = "株式会社ダミー商事"
LOGIN_ID = "dummy-id-77"
PRIVATE = (NAME, "ダミー", "dummy", "axol.jp", "https://", LOGIN_ID, "Users", Path.home().name)
VALUE = "document.getElementById('{}').value"


class AxolSite(Site):
    def _login(self) -> str:
        return PAGE.read_text(encoding="utf-8")


def fake_keyring() -> None:
    import keyring
    import keyring.backend

    class Memory(keyring.backend.KeyringBackend):
        priority = 1

        def get_password(self, _service, _name):
            return "dummy-secret-77"

        def set_password(self, *_args):
            pass

        def delete_password(self, *_args):
            pass

    keyring.set_keyring(Memory())


def break_axol() -> None:
    """Như khi AXOL đổi tên ô mật khẩu: selector của adapter không còn khớp."""
    from shuukatsu import adapters

    broken = replace(adapters.AXOL, password_selector='input[name="dummy-renamed"]')
    adapters.ADAPTERS = tuple(broken if a is adapters.AXOL else a for a in adapters.ADAPTERS)


def add_company() -> None:
    from shuukatsu.paths import DB_NAME, data_dir
    from shuukatsu.store import Store

    store = Store(data_dir() / DB_NAME)
    store.add(NAME, URL, LOGIN_ID)
    store.close()


def drive(window, out: Path):
    """Mỗi yield là số giây chờ trước bước kế tiếp."""
    from shuukatsu import diagnostics
    from shuukatsu.ui import export

    class Browser:
        @staticmethod
        def openUrl(url) -> bool:
            print("\nApp định mở:", bytes(url.toEncoded()).decode("ascii"), flush=True)
            return True

    export.QDesktopServices = Browser
    found: dict[str, str] = {}

    def shoot(name: str) -> None:
        window.grab().save(str(out / f"{name}.png"))

    def js(code: str, name: str = "") -> None:
        window.shell.page().runJavaScript(code, 0, lambda value: found.update({name: value}))

    def click(key: str) -> None:
        js(f"document.querySelector('[data-key={key}]').click()")

    window.resize(1200, 820)
    yield 1
    shoot("1-hoi-bat")
    click("form-save")
    yield 1
    print("Đã bật:", diagnostics.is_on(), flush=True)
    window.open_account(window._store.accounts()[0].id)
    yield 5
    shoot("2-adapter-hong")
    window.show_page("settings")
    yield 1
    js("document.getElementById('pref-diagnostics').scrollIntoView()")
    yield 1
    shoot("3-cai-dat")
    click("view-log")
    yield 1
    shoot("4-xem-log")
    click("form-cancel")
    yield 0.5
    click("report-bug")
    yield 1
    shoot("5-xem-truoc")
    js(VALUE.format("report-title"), "title")
    js(VALUE.format("report-body"), "body")
    yield 0.5
    text = f"{found['title']}\n\n{found['body']}"
    print(f"\n--- bản xem trước ---\n{text}\n---", flush=True)
    leaked = [one for one in PRIVATE if one.lower() in text.lower()]
    print("Lộ dữ liệu:", leaked or "không", flush=True)
    click("form-save")
    yield 1


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shoot", type=Path, metavar="OUT")
    out = parser.parse_args().shoot
    site = AxolSite()
    fake_keyring()
    with tempfile.TemporaryDirectory(prefix="shuukatsu-thu-", ignore_cleanup_errors=True) as tmp:
        os.environ["SHUUKATSU_DATA"] = str(Path(tmp, "data"))
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (
            f'--host-resolver-rules="MAP * 127.0.0.1:{site.port}" --ignore-certificate-errors'
        )
        from PySide6.QtCore import QTimer

        from shuukatsu import __main__ as app

        break_axol()
        add_company()
        real_window = app.ShellWindow

        def make(store):
            window = real_window(store)
            if out:
                out.mkdir(parents=True, exist_ok=True)
                steps = drive(window, out)

                def advance() -> None:
                    wait = next(steps, None)
                    if wait is None:
                        window.close()
                    else:
                        QTimer.singleShot(int(wait * 1000), advance)

                QTimer.singleShot(3000, advance)
            return window

        app.ShellWindow = make
        sys.argv = ["shuukatsu"]
        return app.main()


if __name__ == "__main__":
    sys.exit(main())
