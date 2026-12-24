"""Môi trường test: keyring trong RAM, thư mục dữ liệu tạm, và một site mypage giả qua https.

Mọi tên miền trong trình duyệt test đều trỏ về máy này, nên test không thể chạm tới site thật.
"""

import os
import socket
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import keyring
import keyring.backend
import keyring.errors
import pytest
import trustme

FIXTURES = Path(__file__).parent / "fixtures" / "login"
SITE = "https://mypage.example.jp"
AXOL = "https://axol.jp/zw/s/sample_28/mypage/login"
LOGIN_ID = "dummy-id-77"
SECRET = "dummy-pw-テスト'\"\\</script>"  # có ký tự dễ làm hỏng JS

with socket.socket() as _probe:
    _probe.bind(("127.0.0.1", 0))
    PORT = _probe.getsockname()[1]

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (
    f'--host-resolver-rules="MAP * 127.0.0.1:{PORT}" --ignore-certificate-errors --disable-gpu'
)


class MemoryKeyring(keyring.backend.KeyringBackend):
    priority = 1

    def __init__(self):
        super().__init__()
        self.items = {}

    def set_password(self, service, username, password):
        self.items[service, username] = password

    def get_password(self, service, username):
        return self.items.get((service, username))

    def delete_password(self, service, username):
        if self.items.pop((service, username), None) is None:
            raise keyring.errors.PasswordDeleteError(username)


@pytest.fixture(autouse=True)
def memory_keyring():
    old = keyring.get_keyring()
    backend = MemoryKeyring()
    keyring.set_keyring(backend)
    yield backend
    keyring.set_keyring(old)


@pytest.fixture(autouse=True)
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("SHUUKATSU_DATA", str(tmp_path / "appdata"))
    return tmp_path / "appdata"


@pytest.fixture
def store(data):
    from shuukatsu.paths import data_dir
    from shuukatsu.store import Store

    store = Store(data_dir() / "test.db")
    yield store
    store.close()


class FakeSite:
    """GET /<fixture> trả về fixture đó. POST được ghi lại, rồi trả về trang trong `after_post`.

    `html` cho trang viết ngay trong test: đường dẫn -> HTML, hoặc hàm nhận các trường của form.
    """

    def __init__(self):
        self.reset()

    def reset(self):
        self.posts: list[tuple[str, dict[str, str]]] = []
        self.gets: list[str] = []
        self.referer = ""  # trang dẫn tới lần GET gần nhất
        self.after_post = "home_after_login"
        self.html: dict[str, object] = {}

    def get(self, path: str) -> str:
        name = "axol" if path.endswith("/mypage/login") else path.strip("/")
        return name if (FIXTURES / f"{name}.html").exists() else "home_after_login"


@pytest.fixture(scope="session")
def _server():
    site = FakeSite()

    class Handler(BaseHTTPRequestHandler):
        def _send(self, name: str, path: str = "", fields: dict | None = None) -> None:
            if own := site.html.get(path):
                body = (own(fields or {}) if callable(own) else own).encode()
            else:
                body = (FIXTURES / f"{name}.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            parts = urlsplit(self.path)
            site.gets.append(self.path)
            site.referer = self.headers.get("Referer", "")
            fields = {k: v[0] for k, v in parse_qs(parts.query).items()}
            self._send(site.get(parts.path), parts.path, fields)

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"])).decode()
            fields = {k: v[0] for k, v in parse_qs(body).items()}
            path = urlsplit(self.path).path
            site.posts.append((path, fields))
            self._send(site.after_post, path, fields)

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    server.daemon_threads = True
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    trustme.CA().issue_cert("axol.jp", "mypage.example.jp", "other.example.jp").configure_cert(
        context
    )
    # Bắt tay TLS ở luồng riêng của từng kết nối, không thì một kết nối treo chặn mọi kết nối sau
    server.socket = context.wrap_socket(
        server.socket, server_side=True, do_handshake_on_connect=False
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield site
    server.shutdown()


@pytest.fixture
def site(_server):
    _server.reset()
    return _server


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication

    yield QApplication.instance() or QApplication(["test"])


@pytest.fixture
def wait(qapp):
    def wait(condition, timeout=6.0, what="điều kiện"):
        end = time.monotonic() + timeout
        while not condition():
            if time.monotonic() > end:
                pytest.fail(f"quá {timeout} giây mà chưa đạt: {what}")
            qapp.processEvents()
            time.sleep(0.01)

    return wait


@pytest.fixture
def settle(qapp):
    """Chờ thêm một lúc để chắc là không có gì xảy ra nữa."""

    def settle(seconds=0.8):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            qapp.processEvents()
            time.sleep(0.01)

    return settle


@pytest.fixture
def window(qapp, store, site):
    from shuukatsu.ui import theme
    from shuukatsu.ui.main_window import MainWindow

    window = MainWindow(store)
    window.show()
    yield window
    window.close()
    theme.choose(qapp, "")  # cài đặt màu của test này không được sang test sau
    for _ in range(20):
        qapp.processEvents()


@pytest.fixture
def open_site(window, store, wait):
    """Thêm công ty, mở nó, chờ trang đầu được xử lý xong."""

    from shuukatsu import vault

    def open_site(url, login_id=LOGIN_ID, secret=SECRET, **fields):
        account_id = store.add("株式会社サンプル", url, login_id)
        if fields:
            store.update(account_id, **fields)
        if secret:
            vault.set_password(account_id, secret)
        window.open_account(account_id)
        session = window._sessions[account_id]
        loads = []
        session.view.loadFinished.connect(loads.append)
        session.loads = loads
        wait(lambda: loads, what="trang đầu tải xong")
        return session

    return open_site
