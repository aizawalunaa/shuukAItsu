"""AI dạng plugin: Gemini qua `agy` (mặc định), `claude -p`, ChatGPT qua `codex`, hoặc API key.

Phần API key ở ai_api.py.

Text trang web là nội dung không đáng tin, nên AI luôn chạy không có công cụ,
trong một thư mục tạm trống.
"""

import contextlib
import http.client
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from .diagnostics import Code

if TYPE_CHECKING:
    from .ai_api import Api

TIMEOUT = 180
DEFAULT_PROVIDER = "gemini"
DEFAULT_GEMINI_MODEL = "gemini-4-hydrogen-medium"
CLAUDE_MODELS = {"": "Mặc định của Claude", "haiku": "Haiku", "sonnet": "Sonnet", "opus": "Opus"}
# Ngôn ngữ của giao diện -> cách nói với AI. Phần dặn dò vẫn là tiếng Việt
ANSWER_IN = {"vi": "tiếng Việt", "en": "tiếng Anh", "ja": "tiếng Nhật"}
MODEL_NAME = re.compile(r"[A-Za-z0-9][\w.\-\[\]:/@]*")  # tên model được đưa vào dòng lệnh

# Thử lại ngay cũng vẫn hỏng: hết hạn mức, chưa đăng nhập, sai tên model, agy bỏ mất một cờ
_WONT_HELP = re.compile(
    r"quota|exhausted|usage limit|rate limit|log ?in|logged|auth|credential|invalid model"
    r"|not defined|not supported",
    re.I,
)
# Mỗi lần gọi agy có thư mục cấu hình mới, nên lần nào agy cũng muốn tự cập nhật
_ENV = {"AGY_CLI_DISABLE_AUTO_UPDATE": "1"}
RETRY_AFTER = 1  # giây
CONNECT_WITHIN = 15  # giây
MOST_BYTES = 20_000_000  # câu trả lời của API dài hơn thế là có gì đó sai


class AIError(Exception):
    """Lỗi có thể hiện cho người dùng."""


class Flaky(AIError):
    """Lệnh AI hỏng giữa chừng, thử lại có thể được."""


@dataclass
class Page:
    title: str
    url: str
    text: str
    kind: str = "trang"  # trang_dau, danh_sach_thu, thu, trang, app (dữ liệu app đã lưu)
    sent: str = ""  # ngày gửi, nếu là thư
    key: str = ""  # khóa của thư, xem mailbox.Mail


# Lỗi hay gặp của các CLI, vốn viết bằng tiếng Anh. Xét từ trên xuống
_KNOWN_ERRORS = (
    (r"not defined: -gemini_dir", "Bản agy này không cho dùng cấu hình riêng, chọn Claude"),
    (r"building toolbox", "agy không nạp được một MCP trên máy này"),
    (r"quota|exhausted|usage limit|rate limit", "Hết lượt dùng AI, chờ một lúc rồi thử lại"),
    (r"not logged|log ?in|unauthenticated|credential", "AI chưa đăng nhập trên máy này"),
    (r"ENOTFOUND|ECONN|getaddrinfo|dial tcp|network", "Không kết nối được tới AI"),
)


def _explain(detail: str) -> str:
    """Thêm một câu dễ hiểu trước lời báo lỗi gốc."""
    for pattern, text in _KNOWN_ERRORS:
        if re.search(pattern, detail, re.I):
            return f"{text}. ({detail[:160]})"
    return ""


# Loại lỗi cho phần chẩn đoán. Lời báo lỗi có thể kèm dữ liệu nên chỉ dùng để chọn mã
_CODES = (
    (r"Không tìm thấy (?:lệnh|codex)", Code.AI_NOT_INSTALLED),
    (r"Hết lượt|hết tiền|quota|usage limit|rate limit", Code.AI_NO_QUOTA),
    (r"chưa đăng nhập|not logged|unauthenticated|API key", Code.AI_SIGNED_OUT),
    (r"Không kết nối được", Code.AI_OFFLINE),
    (r"không trả lời sau", Code.AI_TIMEOUT),
    (r"không có model", Code.AI_WRONG_MODEL),
    (r"không đọc được|câu trả lời trống|bị cắt giữa chừng", Code.AI_BAD_ANSWER),
)


def code_of(error: AIError) -> Code:
    said = str(error)
    return next((code for words, code in _CODES if re.search(words, said, re.I)), Code.AI_FAILED)


def _turn_error(output: str) -> str:
    """codex --json: mỗi dòng một JSON, lý do hỏng nằm ở dòng turn.failed."""
    for line in output.splitlines():
        if line.startswith('{"type":"turn.failed"'):
            with contextlib.suppress(ValueError, KeyError, TypeError):
                return str(json.loads(line)["error"]["message"])
    return ""


def _reason(output: str) -> str:
    """Có --output-format json thì lời báo lỗi nằm trong một trường."""
    try:
        data = json.loads(output)
        return str(data.get("error") or data.get("result") or output)
    except (json.JSONDecodeError, AttributeError):
        return output


class Runner:
    """Chạy một lệnh AI, có thể hủy từ luồng khác."""

    def __init__(self, timeout: int = TIMEOUT) -> None:
        self._timeout = timeout
        self._process: subprocess.Popen | None = None
        self._socket: socket.socket | None = None  # cuộc gọi API đang chờ
        self._lock = threading.Lock()
        self._cancelled = False

    def cancel(self) -> None:
        with self._lock:
            self._cancelled = True
            if self._process and self._process.poll() is None:
                self._process.kill()
            self._cut()

    def _cut(self) -> None:
        """Ngắt cuộc gọi API đang chờ. Phải đóng hẳn: trên Windows, shutdown() không đánh thức recv.

        close() thường cũng không được, vì câu trả lời đang đọc dở còn giữ socket.
        """
        if self._socket:
            with contextlib.suppress(OSError):
                socket.close(self._socket.detach())

    @property
    def cancelled(self) -> bool:
        return self._cancelled

    def run(self, command: list[str], prompt: str, cwd: str) -> str:
        with self._lock:
            if self._cancelled:
                raise AIError("Đã hủy.")
            self._process = subprocess.Popen(
                command,
                cwd=cwd,
                env=os.environ | _ENV,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        try:
            out, err = self._process.communicate(prompt.encode("utf-8"), timeout=self._timeout)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.communicate()
            raise AIError(f"AI không trả lời sau {self._timeout} giây.") from None
        if self._cancelled:
            raise AIError("Đã hủy.")
        text = out.decode("utf-8", "replace").strip()
        if self._process.returncode != 0:
            detail = _turn_error(text) or err.decode("utf-8", "replace").strip() or _reason(text)
            if len(detail) > 400:  # lý do thường ở dòng đầu hoặc dòng cuối
                detail = f"{detail[:200]} ... {detail[-200:]}"
            kind = AIError if _WONT_HELP.search(detail) else Flaky
            code = self._process.returncode
            raise kind(_explain(detail) or f"Lệnh AI báo lỗi (mã {code}): {detail}")
        return text

    def fetch(self, method: str, url: str, headers: dict, body: bytes) -> tuple[int, str]:
        """Một lần gọi API: (mã, nội dung). Không theo chuyển hướng, để key không sang nơi khác."""
        parts = urlsplit(url)
        secure = parts.scheme == "https"
        kind = http.client.HTTPSConnection if secure else http.client.HTTPConnection
        link = kind(parts.hostname, parts.port, timeout=min(CONNECT_WITHIN, self._timeout))
        late, connected = threading.Event(), False

        def too_late() -> None:
            late.set()
            self._cut()

        clock = threading.Timer(self._timeout, too_late)  # tính cả khi server gửi nhỏ giọt
        clock.daemon = True
        try:
            link.connect()
            connected = True
            link.sock.settimeout(self._timeout)
            with self._lock:
                self._socket = link.sock  # http.client bỏ link.sock trước khi đọc xong
                if self._cancelled:
                    raise AIError("Đã hủy.")
            clock.start()
            link.request(method, parts.path, body, headers)
            reply = link.getresponse()
            text = reply.read(MOST_BYTES).decode("utf-8", "replace")
            if self._cancelled or late.is_set():
                raise OSError
            return reply.status, text
        except (OSError, http.client.HTTPException) as error:
            if self._cancelled:
                raise AIError("Đã hủy.") from None
            if late.is_set() or (connected and isinstance(error, TimeoutError)):
                raise AIError(f"AI không trả lời sau {self._timeout} giây.") from None
            hopeless = (ConnectionRefusedError, socket.gaierror, ssl.SSLCertVerificationError)
            known = AIError if isinstance(error, hopeless) else Flaky
            raise known(f"Không kết nối được tới {parts.netloc}.") from None
        finally:
            clock.cancel()
            with self._lock:
                self._socket = None
            link.close()


def ask(
    provider: "Gemini | Claude | Codex | Api",
    prompt: str,
    runner: Runner,
    usable: Callable[[str], bool] = lambda _answer: True,
) -> str:
    """Hỏi AI. Lệnh hỏng hoặc câu trả lời không dùng được thì hỏi lại đúng một lần.

    Quá giờ, hủy, hết hạn mức thì không hỏi lại. Lần hai vẫn không dùng được thì vẫn trả về.
    """
    answer = ""
    try:
        answer = provider.ask(prompt, runner)
        if usable(answer):
            return answer
    except Flaky:
        time.sleep(RETRY_AFTER)
    try:
        return provider.ask(prompt, runner)
    except AIError:
        if answer and not runner.cancelled:
            return answer
        raise


def _program(name: str) -> str:
    # Chỉ tìm trong PATH: shutil.which trên Windows còn tìm ở thư mục đang đứng trước
    folders = [f for f in os.environ.get("PATH", "").split(os.pathsep) if Path(f).is_absolute()]
    path = next(filter(None, (shutil.which(str(Path(f, name))) for f in folders)), None)
    if not path:
        raise AIError(f"Không tìm thấy lệnh `{name}` trên máy.")
    return path


class Gemini:
    label = "Gemini (agy)"
    deny = [
        "command(*)",
        "read_file(*)",
        "write_file(*)",
        "read_url(*)",
        "execute_url(*)",
        "mcp(*)",
    ]

    def __init__(self, model: str = ""):
        self.model = model or DEFAULT_GEMINI_MODEL

    def ask(self, prompt: str, runner: Runner) -> str:
        """Hỏi agy bằng một thư mục cấu hình tạm, không phải ~/.gemini của người dùng.

        Nhờ vậy agy không nạp MCP, plugin, luật cá nhân, và hội thoại có nội dung trang nằm
        trong thư mục tạm, xóa cùng thư mục. Đăng nhập của agy nằm ở Credential Manager nên
        không phải đăng nhập lại.
        """
        agy = _program("agy")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            work = Path(tmp, "work")
            work.mkdir()
            settings = Path(tmp, "settings.json")
            settings.write_text(json.dumps({"permissions": {"deny": self.deny}}), encoding="utf-8")
            schema = Path(tmp, "schema.json")
            # Không dùng -p: có -p thì agy bỏ qua stdin
            command = [
                agy, f"--gemini_dir={Path(tmp, 'agy')}",
                "--sandbox", "--no-server", "--disable-slash-commands",
                "--model", self.model, "--settings", str(settings), "--output-format", "json",
                "--log-file", str(Path(tmp, "agy.log")),
            ]  # fmt: skip
            if wanted := getattr(prompt, "schema", ""):
                schema.write_text(wanted, encoding="utf-8")
                command += ["--json-schema", str(schema)]
            try:
                raw = runner.run(command, prompt, str(work))
            except AIError as error:
                if "invalid model" not in str(error):
                    raise
                text = f"agy không có model {self.model}. Mở Cài đặt để chọn lại."
                raise AIError(text) from None
            return self._parse(raw)

    @staticmethod
    def _parse(raw: str) -> str:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            raise Flaky("agy trả về kết quả không đọc được.") from None
        if data.get("status") == "SUCCESS" and isinstance(data.get("structured_output"), dict):
            return json.dumps(data["structured_output"], ensure_ascii=False)
        if data.get("status") != "SUCCESS" or not str(data.get("response") or "").strip():
            reason = str(data.get("error") or data.get("status"))
            kind = AIError if _WONT_HELP.search(reason) else Flaky
            raise kind(_explain(reason) or f"agy không trả lời được: {reason}")
        return data["response"].strip()


class Claude:
    label = "Claude (claude -p)"

    def __init__(self, model: str = ""):
        self.model = model

    def ask(self, prompt: str, runner: Runner) -> str:
        command = [
            _program("claude"), "-p", "--tools", "", "--safe-mode", "--strict-mcp-config",
            "--no-session-persistence",
        ]  # fmt: skip
        wanted = getattr(prompt, "schema", "")
        if wanted:  # luật đi riêng, để AI phân biệt với chữ lấy từ web
            command += ["--output-format", "json", "--json-schema", json.dumps(json.loads(wanted))]
        else:
            command += ["--output-format", "text"]
        if self.model:
            command += ["--model", self.model]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            if not wanted:
                return runner.run(command, prompt, tmp)
            rules, work = Path(tmp, "rules.md"), Path(tmp, "work")
            rules.write_text(prompt.rules, encoding="utf-8")
            work.mkdir()
            command += ["--system-prompt-file", str(rules)]
            return self._parse(runner.run(command, prompt.data, str(work)))

    @staticmethod
    def _parse(raw: str) -> str:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            raise Flaky("claude trả về kết quả không đọc được.") from None
        if isinstance(data.get("structured_output"), dict) and not data.get("is_error"):
            return json.dumps(data["structured_output"], ensure_ascii=False)
        reason = str(data.get("result") or data.get("subtype"))[:400]
        kind = AIError if _WONT_HELP.search(reason) else Flaky
        raise kind(_explain(reason) or f"claude không trả lời được: {reason}")


def _codex() -> str:
    """npm chỉ để codex.cmd trong PATH. Chạy thẳng codex.exe thì bấm Dừng mới tắt được nó."""
    found = Path(_program("codex"))
    if found.suffix.lower() == ".exe":
        return str(found)
    package = found.parent / "node_modules" / "@openai" / "codex"
    real = next(iter(sorted(package.glob("**/bin/codex.exe"))), None)
    if real is None:
        raise AIError("Không tìm thấy codex.exe. Cài lại codex rồi thử lại.")
    return str(real)


class Codex:
    label = "ChatGPT (codex)"
    # codex là agent viết code. Thiếu hai cái đầu thì không còn cách khóa đã thử, nên không chạy
    must_off = ("code_mode_host", "shell_tool")
    off = (
        "unified_exec", "apps", "plugins", "remote_plugin", "browser_use", "browser_use_external",
        "browser_use_full_cdp_access", "in_app_browser", "computer_use", "image_generation",
        "multi_agent", "memories", "hooks", "view_image", "goals", "tool_suggest", "sleep_tool",
        "skill_mcp_dependency_install", "workspace_dependencies", "shell_snapshot", "mentions_v2",
        "model_catalog_lookup", "daemon_auto_start",
    )  # fmt: skip
    # Chỉ là chữ, hoặc là lần thử gọi công cụ đã bị chặn. Loại khác nghĩa là có gì đó đã chạy
    harmless = ("agent_message", "reasoning", "error", "tool_call")

    def __init__(self, model: str = ""):
        self.model = model

    def ask(self, prompt: str, runner: Runner) -> str:
        """Tắt mọi công cụ, bỏ cấu hình cá nhân, không lưu hội thoại.

        Đăng nhập nằm trong ~/.codex nên vẫn dùng thư mục đó, chỉ không đọc config.toml ở đấy.
        AGENTS.md ở đấy thì codex vẫn gửi kèm, không có cách tắt.
        """
        codex = _codex()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            work, rules, schema = Path(tmp, "work"), Path(tmp, "rules.md"), Path(tmp, "schema.json")
            work.mkdir()
            rows = runner.run([codex, "features", "list"], "", str(work)).splitlines()
            known = {row.split()[0] for row in rows if row.strip()}
            if not known.issuperset(self.must_off):
                raise AIError("Bản codex này app chưa khóa được công cụ, chọn AI khác.")
            wanted = getattr(prompt, "schema", "")
            rules.write_text(prompt.rules if wanted else "Trả lời đúng câu hỏi.", encoding="utf-8")
            settings = {
                "web_search": "disabled",
                "approval_policy": "never",
                "project_doc_max_bytes": 0,
                "skills.include_instructions": False,
                "include_environment_context": False,
                "model_reasoning_effort": "medium",
                "model_instructions_file": rules.as_posix(),
            }
            command = [
                codex, "exec", "--ephemeral", "--ignore-user-config", "--ignore-rules",
                "--skip-git-repo-check", "--no-subagents", "--sandbox", "read-only", "--json",
            ]  # fmt: skip
            for name in (*self.must_off, *self.off):
                if name in known:  # tên lạ thì codex báo lỗi, không chạy
                    command += ["--disable", name]
            for name, value in settings.items():
                command += ["-c", f"{name}={json.dumps(value)}"]
            if self.model:
                command += ["--model", self.model]
            if wanted:
                schema.write_text(wanted, encoding="utf-8")
                command += ["--output-schema", str(schema)]
            text = prompt.data if wanted else prompt
            try:
                raw = runner.run([*command, "-"], text, str(work))
            except AIError as error:
                if not re.search(r"model is not supported|invalid model", str(error)):
                    raise
                name = self.model or "mặc định"
                text = f"codex không có model {name}. Mở Cài đặt để chọn lại."
                raise AIError(text) from None
            return self._parse(raw)

    @classmethod
    def _parse(cls, raw: str) -> str:
        answer = reason = ""
        for line in raw.splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            item = event.get("item") or {}
            if item and item.get("type") not in cls.harmless:
                raise AIError("codex đã tự dùng công cụ nên app bỏ câu trả lời này, chọn AI khác.")
            if event.get("type") == "item.completed" and item.get("type") == "agent_message":
                answer = str(item.get("text") or "").strip()
            elif event.get("type") in ("turn.failed", "error"):
                error = event.get("error")
                said = error.get("message") if isinstance(error, dict) else event.get("message")
                reason = str(said or "")[:400]
        if answer and not reason:
            return answer
        kind = AIError if _WONT_HELP.search(reason) else Flaky
        raise kind(_explain(reason) or f"codex không trả lời được: {reason or 'trống'}")


PROVIDERS = {
    "gemini": Gemini.label,
    "claude": Claude.label,
    "codex": Codex.label,
    "api": "API key",
}


def make_provider(
    name: str, model: str = "", address: str = "", key: Callable[[], str | None] = lambda: None
) -> "Gemini | Claude | Codex | Api":
    """address, key chỉ dành cho "api". key là hàm, để chỉ đọc key lúc thật sự gửi."""
    from .ai_api import Api  # ai_api cần Runner ở đây

    if name == "api":
        return Api(address, model, key)
    return {"claude": Claude, "codex": Codex}.get(name, Gemini)(model)


def gemini_models(runner: Runner) -> dict[str, str]:
    """Các model mà `agy` đang cho dùng: tên dùng trong lệnh -> tên để hiện."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        raw = runner.run([_program("agy"), "models"], "", tmp)
    rows = (line.split("\t") for line in raw.splitlines())
    return {r[0]: r[1].strip() for r in rows if len(r) == 2 and MODEL_NAME.fullmatch(r[0])}


def codex_models(runner: Runner) -> dict[str, str]:
    """Các model gói ChatGPT này được dùng, theo thứ tự codex xếp."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        rows = json.loads(runner.run([_codex(), "debug", "models"], "", tmp))["models"]
    return {
        row["slug"]: str(row.get("display_name") or row["slug"])
        for row in rows
        if row.get("visibility") == "list" and MODEL_NAME.fullmatch(row["slug"])
    }
