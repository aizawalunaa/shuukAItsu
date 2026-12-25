"""Đo app: thời gian mở, RAM, CPU, thời gian Cập nhật tất cả, dung lượng dữ liệu.

    uv run --with psutil python scripts/measure.py start     mở app 5 lần
    uv run --with psutil python scripts/measure.py open      rảnh, mở 1 công ty, mở 6 công ty
    uv run --with psutil python scripts/measure.py update    Cập nhật tất cả 11 công ty, hai lượt
    uv run --with psutil python scripts/measure.py sizes     dung lượng dữ liệu thật, chỉ in số

Ba lệnh đầu dùng thư mục dữ liệu tạm, keyring trong RAM, AI giả và mypage giả trên máy này: mọi tên
miền trỏ về 127.0.0.1. Cửa sổ app hiện thật trên màn hình, vì chạy ẩn thì GPU và RAM ra số khác.
"""

import argparse
import base64
import hashlib
import json
import os
import socket
import ssl
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

COMPANIES = 11
AI_SECONDS = 6
HTML_DELAY, ASSET_DELAY = 0.25, 0.04  # giây máy chủ giả chờ trước khi trả lời
IMAGES, IMAGE_BYTES = 10, 100_000
STALL = 0.05  # luồng giao diện đứng lâu hơn chừng này giây thì ghi lại
MB = 1024 * 1024


# --- tiến trình con: chính app, thêm vài mốc thời gian ---
def stamp(name: str, **more: object) -> None:
    print(json.dumps({"at": time.time(), "name": name, **more}), flush=True)


def child(scenario: str, rounds: int) -> int:
    stamp("python")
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
    stamp("measuring tools")  # không tính vào thời gian của app

    from shuukatsu import __main__ as app
    from shuukatsu.ui import ai_job

    stamp("imports")

    class FakeAI:
        label = "AI giả"

        def ask(self, _prompt, _runner):
            time.sleep(AI_SECONDS)
            return '{"tin_moi": [{"y": "thử", "khoi": "chung"}], "su_kien": []}'

    ai_job.make_provider = lambda *_: FakeAI()
    real_window = app.ShellWindow
    kept = []

    def make(store):
        stamp("window begins")
        window = real_window(store)
        stamp("window built")
        kept.append(Script(window, store, scenario, rounds))
        return window

    app.ShellWindow = make
    sys.argv = ["shuukatsu"]
    return app.main()


class Script:
    """Kịch bản chạy trong app, từng bước một, bằng generator trả về số giây hoặc điều kiện chờ."""

    READY = (
        "document.querySelectorAll('#companies li').length > 0 && !!document.querySelector('.page')"
    )

    def __init__(self, window, store, scenario: str, rounds: int):
        from PySide6.QtCore import QTimer

        self.window, self.store, self.rounds = window, store, rounds
        self._later = QTimer.singleShot
        self._main = threading.get_ident()
        self._beat = time.monotonic()
        self._watching = False
        self._pulse = QTimer(window, interval=5)
        self._pulse.timeout.connect(self._on_beat)
        self._steps = getattr(self, scenario)()
        self._painted = False
        self._later(0, self._look)

    # --- app dùng được từ lúc nào ---
    def _look(self) -> None:
        self.window.shell.page().runJavaScript(self.READY, 0, self._on_look)

    def _on_look(self, ready: object) -> None:
        if not ready:
            self._later(10, self._look)
            return
        # Có dữ liệu trong DOM rồi, chờ tới lúc khung hình đó được vẽ ra
        page = self.window.shell.page()
        page.runJavaScript(
            "requestAnimationFrame(() => requestAnimationFrame(() => { window.seen = 1; }))"
        )
        self._until(lambda: self._painted or self._ask_painted(), self._begin)

    def _ask_painted(self) -> bool:
        def done(seen: object) -> None:
            self._painted = bool(seen)

        self.window.shell.page().runJavaScript("window.seen === 1", 0, done)
        return False

    def _until(self, ready, then) -> None:
        if ready():
            then()
        else:
            self._later(10, lambda: self._until(ready, then))

    def _begin(self) -> None:
        stamp("usable")
        self._beat = time.monotonic()  # không thì cả đoạn mở app bị tính là đứng
        self._pulse.start()
        self._watching = True
        threading.Thread(target=self._watch, daemon=True).start()
        self._advance()

    def _advance(self) -> None:
        try:
            step = next(self._steps)
        except StopIteration:
            self._watching = False
            self.window.close()
            return
        if callable(step):
            self._until(step, self._advance)
        else:
            self._later(int(step * 1000), self._advance)

    # --- luồng giao diện bị đứng ở đâu ---
    def _on_beat(self) -> None:
        self._beat = time.monotonic()

    def _watch(self) -> None:
        where, seen = "", 0.0
        while self._watching:
            late = time.monotonic() - self._beat
            if late > STALL:
                if late > seen:
                    where, seen = self._where(), late
            elif seen:
                stamp("stall", seconds=seen, where=where)
                where, seen = "", 0.0
            time.sleep(0.005)

    def _where(self) -> str:
        frame, lines = sys._current_frames().get(self._main), []
        while frame and len(lines) < 3:
            path = Path(frame.f_code.co_filename)
            if "shuukatsu" in path.parts and path.name != Path(__file__).name:
                lines.append(f"{path.name}:{frame.f_lineno} {frame.f_code.co_name}")
            frame = frame.f_back
        return " < ".join(lines) or "Qt"

    # --- các kịch bản ---
    def start(self):
        yield 0.2

    def open(self):
        yield 4
        stamp("phase", phase="rảnh")
        yield 8
        stamp("phase", phase="")
        ids = [a.id for a in self.store.accounts()]
        for count in (1, 6):
            for account_id in ids[:count]:
                self.window.open_account(account_id)
                yield self.window._sessions[account_id].at_top
            yield 4
            stamp("phase", phase=f"mở {count} công ty")
            yield 6
            stamp("phase", phase="")
        self.window.show_page("home")
        self.window._close_all()
        yield 4
        stamp("phase", phase="đã đóng cả 6")
        yield 5
        stamp("phase", phase="")

    def update(self):
        yield 3
        self.store.set_setting("update_all_mail_ok", "1")
        updater = self.window.updater
        for number in range(1, self.rounds + 1):
            stamp("phase", phase=f"cập nhật lượt {number}")
            begun = time.monotonic()
            self.window._update_all()
            yield lambda: not (updater._queue or updater._lanes)
            pages = time.monotonic() - begun
            yield lambda: not updater.running
            stamp(
                "update",
                round=number,
                pages=pages,
                total=time.monotonic() - begun,
                bad=sum(o.attention for o in updater.outcomes),
                notes=sorted({o.text for o in updater.outcomes}),
            )
            stamp("phase", phase="")
            yield 4
            stamp("phase", phase=f"xong lượt {number}")
            yield 5
            stamp("phase", phase="")


# --- mypage giả ---
class Site:
    """Trang login, trang đầu, hộp thư 3 thư, kèm CSS, JS và ảnh cho nặng gần như trang thật."""

    def __init__(self):
        import trustme
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        from cryptography.x509 import load_pem_x509_certificate

        self.assets = 0
        cert = trustme.CA().issue_cert("*.example.jp")
        public = load_pem_x509_certificate(cert.cert_chain_pems[0].bytes()).public_key()
        der = public.public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
        # Tin đúng chứng chỉ này thay vì bỏ qua mọi lỗi: trang có lỗi chứng chỉ thì Chromium
        # không ghi cache, đo dung lượng sẽ sai
        self.spki = base64.b64encode(hashlib.sha256(der).digest()).decode("ascii")
        site = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                site.answer(self)

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                site.answer(self, logged_in=True)

            def log_message(self, *_args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.server.handle_error = lambda *_: None  # Chromium bỏ dở kết nối là chuyện thường
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        cert.configure_cert(context)
        # Bắt tay TLS ở luồng riêng của từng kết nối, không thì các kết nối phải chờ nhau
        self.server.socket = context.wrap_socket(
            self.server.socket, server_side=True, do_handshake_on_connect=False
        )
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def answer(self, request: BaseHTTPRequestHandler, logged_in: bool = False) -> None:
        path, _, query = request.path.partition("?")
        if path.startswith("/asset/"):
            self.assets += 1
            time.sleep(ASSET_DELAY)
            kind, body = self._asset(path)
            self._send(request, body, kind, "max-age=86400")
            return
        time.sleep(HTML_DELAY)
        logged_in = logged_in or "sid=" in request.headers.get("Cookie", "")
        body = self._page(path, query) if logged_in else self._login()
        self._send(request, body.encode(), "text/html; charset=utf-8", "no-store", logged_in)

    @staticmethod
    def _send(request, body: bytes, kind: str, cache: str, cookie: bool = False) -> None:
        request.send_response(200)
        request.send_header("Content-Type", kind)
        request.send_header("Content-Length", str(len(body)))
        request.send_header("Cache-Control", cache)
        if cookie:
            request.send_header("Set-Cookie", "sid=dummy; Path=/; Max-Age=86400; Secure")
        request.end_headers()
        request.wfile.write(body)

    @staticmethod
    def _asset(path: str) -> tuple[str, bytes]:
        if path.endswith(".css"):
            rules = "".join(f".c{i}{{padding:{i % 9}px;color:#333}}\n" for i in range(5000))
            return "text/css", rules.encode()
        if path.endswith(".js"):
            code = "".join(f"function f{i}(a){{return a*{i}+'{i}'}}\n" for i in range(9000))
            return "text/javascript", code.encode()
        # BMP không nén, 24 bit: đúng số byte mong muốn mà không cần thư viện ảnh
        side = int((IMAGE_BYTES / 3) ** 0.5) // 4 * 4
        size = side * side * 3
        head = b"BM" + (54 + size).to_bytes(4, "little") + bytes(4) + (54).to_bytes(4, "little")
        info = (40).to_bytes(4, "little") + side.to_bytes(4, "little") * 2
        info += (1).to_bytes(2, "little") + (24).to_bytes(2, "little") + bytes(4)
        info += size.to_bytes(4, "little") + bytes(16)
        return "image/bmp", head + info + os.urandom(size)

    @staticmethod
    def _frame(title: str, body: str) -> str:
        images = "".join(f'<img src="/asset/{i}.bmp" width=90>' for i in range(IMAGES))
        return (
            f'<!DOCTYPE html><html lang="ja"><meta charset="utf-8"><title>{title}</title>'
            f'<link rel="stylesheet" href="/asset/a.css"><script src="/asset/a.js"></script>'
            f"<body>{body}<footer>{images}</footer></body></html>"
        )

    def _login(self) -> str:
        return self._frame(
            "ログイン",
            '<form action="/login" method="post"><label for="f1">ログインID</label>'
            '<input type="text" id="f1" name="f1"><label for="f2">パスワード</label>'
            '<input type="password" id="f2" name="f2">'
            '<input type="submit" value="ログイン"></form>',
        )

    def _page(self, path: str, query: str) -> str:
        out = '<a href="/logout">ログアウト</a>'
        if path == "/mails":
            rows = "".join(
                f'<tr><td>未読</td><td>2026/12/{i:02} 10:00</td><td><a href="/mail?id={i}">'
                f"会社説明会のご案内 {i}</a></td></tr>"
                for i in (20, 15, 10)
            )
            return self._frame("受信箱", f"{out}<h1>受信箱</h1><table>{rows}</table>")
        if path == "/mail":
            return self._frame("メール", f"{out}<h1>会社説明会 {query}</h1><p>締切 2027/01/31</p>")
        news = "".join(f"<li>2027/01/{i:02} お知らせ {i} のご案内</li>" for i in range(1, 29))
        box = '<a href="/mails">メッセージ一覧</a>'
        return self._frame("マイページ", f"{out}{box}<h2>お知らせ</h2><ul>{news}</ul>")


# --- tiến trình đo ---
def seed(folder: Path) -> None:
    """Dữ liệu cỡ như đang dùng thật: mỗi công ty vài sự kiện và vài bản tóm tắt."""
    os.environ["SHUUKATSU_DATA"] = str(folder)
    from shuukatsu import diagnostics
    from shuukatsu.paths import DB_NAME, data_dir
    from shuukatsu.store import Event, Store

    diagnostics.turn(False)  # đã hỏi rồi, để khung hỏi không che màn hình
    store = Store(data_dir() / DB_NAME)
    for i in range(1, COMPANIES + 1):
        account_id = store.add(f"株式会社ダミー{i}", f"https://c{i}.example.jp/", "dummy-id-77")
        for n in range(6):
            store.add_events(
                account_id,
                [Event("deadline", f"2027-01-{i + n:02}", "23:59", f"Nộp ES {n}", f"ES{n} 締切")],
            )
        for _ in range(4):
            store.add_summary(account_id, "マイページ", "AI giả", "- việc cần làm\n" * 60)
    store.close()


class Usage:
    """Lấy mẫu cả cây tiến trình của app."""

    def __init__(self, pid: int):
        import psutil

        self._psutil, self._root = psutil, psutil.Process(pid)
        self.samples: list[dict] = []
        self._known: dict[int, object] = {}
        self._cpu: dict[int, float] = {}
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self._take()
            except self._psutil.Error:
                pass
            self._stop.wait(0.4)

    def _take(self) -> None:
        private, engines, renderers = 0, 0, 0
        for process in [self._root, *self._root.children(recursive=True)]:
            try:
                known = self._known.setdefault(process.pid, (process, process.cmdline()))
                name, command = process.name(), known[1]
                if name == "conhost.exe":
                    continue
                private += process.memory_full_info().uss
                times = process.cpu_times()
                self._cpu[process.pid] = times.user + times.system
            except self._psutil.Error:
                continue
            if "QtWebEngineProcess" in name:
                engines += 1
                renderers += "--type=renderer" in command
        self.samples.append(
            {
                "at": time.time(),
                "ram": private / MB,
                "cpu": sum(self._cpu.values()),
                "engines": engines,
                "renderers": renderers,
            }
        )

    def stop(self) -> None:
        self._stop.set()
        self._thread.join()

    def between(self, begin: float, end: float) -> dict | None:
        rows = [s for s in self.samples if begin <= s["at"] <= end]
        if len(rows) < 2:
            return None
        span = rows[-1]["at"] - rows[0]["at"]
        return {
            "RAM đỉnh MB": round(max(r["ram"] for r in rows)),
            "RAM giữa MB": round(statistics.median(r["ram"] for r in rows)),
            "CPU % một nhân": round(100 * (rows[-1]["cpu"] - rows[0]["cpu"]) / span, 1),
            "QtWebEngineProcess đỉnh": max(r["engines"] for r in rows),
            "trong đó renderer": max(r["renderers"] for r in rows),
        }


def launch(scenario: str, folder: Path, site: Site, rounds: int = 1) -> tuple[list, Usage, float]:
    env = os.environ | {
        "SHUUKATSU_DATA": str(folder),
        "QTWEBENGINE_CHROMIUM_FLAGS": (
            f'--host-resolver-rules="MAP * 127.0.0.1:{site.port}" '
            f"--ignore-certificate-errors-spki-list={site.spki}"
        ),
    }
    command = [sys.executable, __file__, "--child", scenario, "--rounds", str(rounds)]
    begun = time.time()
    process = subprocess.Popen(command, env=env, stdout=subprocess.PIPE, encoding="utf-8")
    usage = Usage(process.pid)
    stamps = []
    for line in process.stdout:
        with_name = json.loads(line)
        stamps.append(with_name)
        if with_name["name"] in ("update", "phase") and with_name.get("phase") != "":
            print("  ", with_name.get("phase") or "xong", flush=True)
    code = process.wait()
    usage.stop()
    if code:
        print(f"App thoát với mã {code}")
    return stamps, usage, begun


def report_phases(stamps: list, usage: Usage) -> None:
    phase, begun = "", 0.0
    for one in stamps:
        if one["name"] != "phase":
            continue
        if phase and (row := usage.between(begun, one["at"])):
            print(f"{phase}: {json.dumps(row, ensure_ascii=False)}")
        phase, begun = one["phase"], one["at"]


def report_stalls(stamps: list) -> None:
    stalls = sorted((s for s in stamps if s["name"] == "stall"), key=lambda s: -s["seconds"])
    total = sum(s["seconds"] for s in stalls)
    print(f"Luồng giao diện đứng quá {STALL * 1000:.0f} ms: {len(stalls)} lần, cộng {total:.1f} s")
    places: dict[str, list[float]] = {}
    ready = next((s["at"] for s in stamps if s["name"] == "usable"), 0)
    for one in stalls[:5]:
        print(f"  giây thứ {one['at'] - ready:.1f} sau khi mở: {one['seconds'] * 1000:.0f} ms")
    for one in stalls:
        places.setdefault(one["where"], []).append(one["seconds"])
    for where, times in sorted(places.items(), key=lambda p: -sum(p[1]))[:10]:
        print(f"  {len(times):3} lần, dài nhất {max(times) * 1000:4.0f} ms  {where}")


def folder_sizes(folder: Path) -> dict[str, float]:
    """MB theo loại. Chỉ cộng dung lượng, không mở file, không in tên công ty."""
    sizes: dict[str, float] = {}
    for path in folder.rglob("*"):
        try:
            if not path.is_file():
                continue
            parts, size = path.relative_to(folder).parts, path.stat().st_size
        except OSError:
            continue
        kind = parts[0]
        if kind == "profiles" and len(parts) > 3:
            kind = f"profiles/*/{parts[2]}"
        elif kind == "profiles":
            kind = "profiles/* (cookie và file lẻ)"
        elif len(parts) > 1:
            kind = f"{parts[0]}/"
        sizes[kind] = sizes.get(kind, 0) + size / MB
    return dict(sorted(sizes.items(), key=lambda item: -item[1]))


def show_sizes(folder: Path) -> None:
    sizes = folder_sizes(folder)
    print(f"Dung lượng dữ liệu: {sum(sizes.values()):.1f} MB")
    for kind, size in list(sizes.items())[:12]:
        print(f"  {size:8.1f} MB  {kind}")


def measure_start(folder: Path, site: Site) -> None:
    rows = []
    for number in range(5):
        stamps, _usage, begun = launch("start", folder, site)
        at = {s["name"]: s["at"] - begun for s in stamps}
        tools = at["measuring tools"] - at["python"]
        order = ["python", "imports", "window begins", "window built", "usable"]
        row = {name: at[name] - (tools if name != "python" else 0) for name in order}
        rows.append(row)
        text = ", ".join(f"{name} {value:.2f}" for name, value in row.items())
        print(f"lần {number + 1}: {text}")
    middle = {name: statistics.median(r[name] for r in rows) for name in rows[0]}
    print("giữa :", ", ".join(f"{name} {value:.2f}" for name, value in middle.items()))
    # shuukatsu.bat chạy lệnh này trước khi mở app
    times = []
    for _ in range(3):
        begun = time.time()
        subprocess.run(["uv", "sync", "-q"], check=True)
        times.append(time.time() - begun)
    print(f"uv sync trong shuukatsu.bat: {statistics.median(times):.2f}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("what", choices=["start", "open", "update", "sizes"], nargs="?")
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--child", choices=["start", "open", "update"], help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        return child(args.child, args.rounds)
    if args.what is None:
        parser.error("chọn start, open, update hoặc sizes")
    if args.what == "sizes":
        from shuukatsu.paths import data_dir

        show_sizes(data_dir())
        return 0

    site = Site()
    with tempfile.TemporaryDirectory(prefix="shuukatsu-do-", ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp, "data")
        seed(folder)
        if args.what == "start":
            measure_start(folder, site)
            return 0
        stamps, usage, _begun = launch(args.what, folder, site, args.rounds)
        report_phases(stamps, usage)
        for one in (s for s in stamps if s["name"] == "update"):
            pages, total = f"{one['pages']:.1f} s", f"{one['total']:.1f} s"
            print(f"lượt {one['round']}: đọc trang {pages}, cả AI {total}, cần xem {one['bad']}")
            print("  ", " | ".join(one["notes"]))
        report_stalls(stamps)
        print(f"File CSS, JS, ảnh máy chủ giả phải gửi: {site.assets}")
        show_sizes(folder)
    return 0


if __name__ == "__main__":
    socket.setdefaulttimeout(30)
    sys.exit(main())
