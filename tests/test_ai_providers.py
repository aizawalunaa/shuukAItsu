"""ChatGPT qua codex và AI nối bằng API key."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from PySide6.QtWidgets import QMessageBox

from shuukatsu import ai, ai_api, trial, vault
from shuukatsu.ai_api import Api, clean_address, host
from shuukatsu.ui import ai_job
from shuukatsu.ui.api_dialog import ApiDialog

KEY = "sk-dummy-dummy-dummy"
REPLY = {
    "su_kien": [
        {"ngay": "2099-01-21", "gio": "23:59"},
        {"ngay": "2099-01-26", "gio": "12:00"},
    ]
}


# --- cổng API ---
class Server(ThreadingHTTPServer):
    """API giả. answer(yêu cầu) trả về (mã, dữ liệu)."""

    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.asked: list[dict] = []
        self.keys: list[str | None] = []
        self.answer = lambda _body: (200, said(json.dumps(REPLY)))
        self.models = {"data": [{"id": "dummy-b"}, {"id": "dummy-a"}, {"id": "--xấu"}, "x"]}

    @property
    def address(self) -> str:
        return f"http://127.0.0.1:{self.server_port}/v1"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def _reply(self, status: int, data: object) -> None:
        if data == "nhỏ giọt":
            self.send_response(200)
            self.end_headers()
            for _ in range(100):
                self.wfile.write(b" ")
                time.sleep(0.1)
        raw = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(status)
        if status == 302:
            self.send_header("Location", "/v1/khac")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self.server.keys.append(self.headers["Authorization"])
        assert self.path == "/v1/models"
        self._reply(200, self.server.models)

    def do_POST(self):
        self.server.keys.append(self.headers["Authorization"])
        assert self.path == "/v1/chat/completions"
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.asked.append(body)
        try:
            self._reply(*self.server.answer(body))
        except OSError:
            pass  # app đã ngắt


def said(text: str | None, end: str = "stop", **more) -> dict:
    return {"choices": [{"message": {"content": text}, "finish_reason": end}]} | more


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr(ai_api, "_shape_of", {})
    server = Server()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def api(server, key: str = KEY, model: str = "dummy-a") -> Api:
    return Api(server.address, model, lambda: key)


def test_api_gets_rules_data_and_schema(server):
    question = trial.question()
    assert trial.passed(api(server).ask(question, ai.Runner(5)))
    (body,) = server.asked
    assert body["model"] == "dummy-a" and server.keys == [f"Bearer {KEY}"]
    assert [m["role"] for m in body["messages"]] == ["system", "user"]
    assert body["messages"][0]["content"] == question.rules
    assert body["messages"][1]["content"] == question.data
    assert body["response_format"]["json_schema"]["schema"] == json.loads(question.schema)
    assert "tools" not in body and KEY not in json.dumps(body)


def test_api_without_schema_support_is_asked_in_words(server):
    """Hãng không nhận schema: lùi dần, lần sau vào thẳng cách đã chạy được."""

    def answer(body):
        kind = body.get("response_format", {}).get("type")
        if kind == "json_schema":
            return 400, {"error": {"message": "response_format is unavailable"}}
        return 200, said(f"<think>hmm {{}}</think>\n```json\n{json.dumps(REPLY)}\n```")

    server.answer = answer
    for _ in range(2):
        assert trial.passed(api(server).ask(trial.question(), ai.Runner(5)))
    kinds = [b.get("response_format", {}).get("type") for b in server.asked]
    assert kinds == ["json_schema", "json_object", "json_object"]
    assert '"su_kien"' in server.asked[-1]["messages"][0]["content"]  # schema nằm trong lời dặn


def test_plain_question_to_api(server):
    server.answer = lambda _body: (200, said(" OK "))
    assert api(server).ask("Trả lời đúng một chữ: OK", ai.Runner(5)) == "OK"
    assert "response_format" not in server.asked[0]


@pytest.mark.parametrize(
    ("status", "data", "words", "again"),
    [
        (401, {"error": {"message": f"Incorrect API key: {KEY}"}}, "API key không đúng", False),
        (400, [{"error": {"message": "Please pass a valid API key"}}], "API key không đúng", False),
        (402, {"error": {"message": "no money"}}, "hết tiền", False),
        (429, {"error": "slow down"}, "Hết lượt", False),
        (404, {"error": {"message": "no such model"}}, "no such model", False),
        (400, {"error": {"message": f"bad thing {KEY}"}}, r"mã 400.*bad thing \*\*\*", False),
        (302, {}, "mã 302", False),  # không đi theo, để key không sang nơi khác
        (503, b"<html>busy</html>", "mã 503", True),
        (200, b"<html>", "không đọc được", True),
        (200, {"choices": []}, "không đọc được", True),
        (200, said(None), "trống", True),
        (200, said("{", "length"), "bị cắt giữa chừng", False),
    ],
)
def test_api_errors(server, status, data, words, again):
    server.answer = lambda _body: (status, data)
    with pytest.raises(ai.AIError, match=words) as caught:
        api(server).ask(trial.question(), ai.Runner(5))
    assert isinstance(caught.value, ai.Flaky) is again
    assert KEY not in str(caught.value)


def test_api_that_lost_part_of_the_page_is_not_trusted(server):
    """Ollama để ngữ cảnh mặc định thì lặng lẽ bỏ đầu trang."""
    server.answer = lambda _body: (200, said("{}", usage={"prompt_tokens": 500}))
    with pytest.raises(ai.AIError, match="một phần trang"):
        api(server).ask(trial.question(), ai.Runner(5))
    server.answer = lambda _body: (200, said("{}", usage={"prompt_tokens": 4000}))
    assert api(server).ask(trial.question(), ai.Runner(5)) == "{}"


@pytest.mark.parametrize("drip", [True, False])
@pytest.mark.parametrize("cancel", [True, False])
def test_api_can_be_stopped_and_has_a_time_limit(server, cancel, drip):
    """Cả khi server im lặng lẫn khi nó gửi từng chút một."""
    go = threading.Event()
    server.answer = lambda _body: (drip or go.wait(20)) and (200, "nhỏ giọt")
    runner = ai.Runner(20 if cancel else 1)
    if cancel:
        threading.Timer(0.3, runner.cancel).start()
    start = time.monotonic()
    with pytest.raises(ai.AIError, match="Đã hủy" if cancel else "sau 1 giây") as caught:
        api(server).ask("x", runner)
    go.set()
    assert time.monotonic() - start < 5 and type(caught.value) is ai.AIError


def test_nothing_is_sent_without_a_key_or_a_model():
    runner = ai.Runner(1)
    for provider, words in (
        (Api("", "", lambda: KEY), "Chưa nối"),
        (Api("https://api.example.invalid", "", lambda: KEY), "Chưa nối"),
        (Api("https://api.example.invalid", "dummy", lambda: None), "Chưa có API key"),
        (Api("https://api.example.invalid", "dummy", lambda: "dummy\r\nX: 1"), "ký tự lạ"),
    ):
        with pytest.raises(ai.AIError, match=words):
            provider.ask("x", runner)


def test_no_server_on_this_computer(server):
    server.shutdown()
    server.server_close()
    with pytest.raises(ai.AIError, match="Không kết nối được tới 127.0.0.1"):
        api(server).ask("x", ai.Runner(5))


@pytest.mark.parametrize(
    ("typed", "address"),
    [
        (" https://api.example.com/v1/ ", "https://api.example.com/v1"),
        ("https://api.example.com/v1/chat/completions", "https://api.example.com/v1"),
        ("http://localhost:11434/v1", "http://localhost:11434/v1"),
        ("http://127.0.0.1:1234", "http://127.0.0.1:1234"),
        ("http://api.example.com/v1", ""),  # key đi ra mạng không mã hóa
        ("http://localhost.example.com/v1", ""),
        ("https://dummy:dummy@example.com/v1", ""),
        ("https://example.com/v1?key=dummy", ""),
        ("https://example.com:abc/v1", ""),
        ("https://exa mple.com/v1", ""),
        ("api.example.com", ""),
        ("", ""),
    ],
)
def test_addresses(typed, address):
    assert clean_address(typed) == address


def test_key_belongs_to_one_service(store):
    vault.set_ai_key("a.example.com", KEY)
    store.set_setting("ai_provider", "api")
    store.set_setting("api_model", "dummy")
    for address, key in (("https://a.example.com/v1", KEY), ("https://b.example.com/v1", None)):
        store.set_setting("api_url", address)
        provider = ai_job.chosen_provider(store)
        assert provider._key() == key and provider.label == f"API ({host(address)})"
    assert KEY.encode() not in store.path.read_bytes()


def test_trial_wants_exactly_the_two_deadlines():
    rows = REPLY["su_kien"]
    assert trial.passed(json.dumps(REPLY))
    for wrong in (
        "OK",
        json.dumps({"su_kien": rows[:1]}),
        json.dumps({"su_kien": [*rows, {"ngay": "2099-02-01", "gio": ""}]}),  # ngày nghỉ
    ):
        assert not trial.passed(wrong)


# --- hộp thoại ---
@pytest.fixture
def dialog(qapp, store, monkeypatch):
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _parent, _title, text: warned.append(text))
    dialog = ApiDialog(None, store)
    dialog.warned = warned
    yield dialog
    dialog.done(0)


def test_connecting_a_service(dialog, store):
    dialog.service.setCurrentIndex(dialog.service.findText("DeepSeek"))
    dialog.service.activated.emit(0)
    assert dialog.address.text() == "https://api.deepseek.com"
    dialog.accept()
    dialog.model.setEditText("dummy-model")
    dialog.accept()
    assert dialog.warned == ["Cần có tên model.", "Cần có API key."]
    dialog.key.setText(KEY)
    dialog.accept()
    assert dialog.result() and vault.get_ai_key("api.deepseek.com") == KEY
    assert store.get_setting("api_model") == "dummy-model" and dialog.key.text() == ""

    again = ApiDialog(None, store)
    assert again.service.currentText() == "DeepSeek" and again.model.currentText() == "dummy-model"
    assert "giữ key" in again.key.placeholderText() and not again.forget.isHidden()
    again.address.setText("http://api.deepseek.com")
    again.accept()
    assert "https://" in dialog.warned[-1]
    again.address.setText("https://api.example.com/v1")  # nơi khác thì phải nhập key khác
    assert again.service.currentText() == "Khác" and again.forget.isHidden()
    again.address.setText("https://api.deepseek.com")
    again.forget.click()
    assert vault.get_ai_key("api.deepseek.com") is None and again.forget.isHidden()
    again.done(0)


def test_models_are_listed_in_the_dialog(dialog, server, wait):
    dialog.address.setText(server.address)
    dialog.key.setText(KEY)
    dialog.model.setEditText("đang gõ")
    dialog.look.click()
    wait(lambda: dialog.look.isEnabled())
    assert [dialog.model.itemText(i) for i in range(dialog.model.count())] == ["dummy-a", "dummy-b"]
    assert dialog.model.currentText() == "đang gõ" and server.keys == [f"Bearer {KEY}"]
    server.models = {}
    dialog.look.click()
    wait(lambda: dialog.look.isEnabled())
    assert "không đưa danh sách" in dialog.note.text()


# --- codex ---
FEATURES = "code_mode_host  stable  true\nshell_tool  stable  true\napps  stable  true"


class FakeCodex(ai.Runner):
    def __init__(self, *lines: dict, features: str = FEATURES):
        super().__init__()
        self.lines, self.features, self.command = lines, features, []

    def run(self, command, prompt, cwd):
        assert not list(Path(cwd).iterdir())
        if "features" in command:
            return self.features
        self.command, self.stdin = command, prompt
        for part in command:
            if part.startswith("model_instructions_file="):
                path = Path(json.loads(part.split("=", 1)[1]))
                self.rules = path.read_text(encoding="utf-8")
        return "\n".join(json.dumps(line) for line in self.lines)


def item(kind: str, **more) -> dict:
    return {"type": "item.completed", "item": {"type": kind, **more}}


@pytest.fixture
def codex(monkeypatch):
    monkeypatch.setattr(ai, "_codex", lambda: "codex.exe")


def test_codex_runs_locked(codex):
    question = trial.question()
    answer = json.dumps(REPLY)
    tried = item("tool_call", tool="exec")  # có thử gọi, nhưng đã bị chặn
    runner = FakeCodex(
        tried, item("agent_message", text="để xem"), item("agent_message", text=answer)
    )
    assert ai.Codex("gpt-dummy").ask(question, runner) == answer
    command = runner.command
    off = [command[i + 1] for i, part in enumerate(command) if part == "--disable"]
    assert off == ["code_mode_host", "shell_tool", "apps"]  # chỉ tắt thứ bản này có
    for part in ("--ephemeral", "--ignore-user-config", "read-only", 'web_search="disabled"'):
        assert part in command
    assert 'approval_policy="never"' in command and command[-1] == "-"
    assert command[command.index("--model") + 1] == "gpt-dummy"
    assert runner.rules == question.rules and runner.stdin == question.data


def test_codex_that_cannot_be_locked_is_not_run(codex):
    runner = FakeCodex(features="apps  stable  true")
    with pytest.raises(ai.AIError, match="chưa khóa được"):
        ai.Codex().ask("x", runner)
    assert runner.command == []


@pytest.mark.parametrize("kind", ["command_execution", "mcp_tool_call", "web_search", "lạ"])
def test_answer_is_dropped_when_codex_used_a_tool(codex, kind):
    with pytest.raises(ai.AIError, match="tự dùng công cụ") as caught:
        ai.Codex().ask("x", FakeCodex(item(kind), item("agent_message", text="xong")))
    assert type(caught.value) is ai.AIError


def test_codex_errors(codex):
    def failed(text):
        return {"type": "turn.failed", "error": {"message": text}}

    with pytest.raises(ai.AIError, match="Hết lượt dùng AI") as caught:
        ai.Codex().ask("x", FakeCodex(failed("You've hit your usage limit.")))
    assert type(caught.value) is ai.AIError
    with pytest.raises(ai.Flaky, match="codex không trả lời được"):
        ai.Codex().ask("x", FakeCodex())
    line = json.dumps(failed("The 'x' model is not supported"), separators=(",", ":"))
    assert (
        ai._turn_error(f'{{"type":"thread.started"}}\n{line}') == "The 'x' model is not supported"
    )

    class Broken(FakeCodex):
        def run(self, command, prompt, cwd):
            if "features" not in command:
                raise ai.AIError("Lệnh AI báo lỗi (mã 1): The 'x' model is not supported")
            return super().run(command, prompt, cwd)

    with pytest.raises(ai.AIError, match="codex không có model gpt-dummy"):
        ai.Codex("gpt-dummy").ask("x", Broken())


def test_codex_program_is_the_real_exe(monkeypatch, tmp_path):
    """Chạy codex.cmd thì bấm Dừng chỉ tắt cmd, codex vẫn chạy tiếp."""
    monkeypatch.setattr(ai.shutil, "which", lambda _name: str(tmp_path / "codex.CMD"))
    with pytest.raises(ai.AIError, match="codex.exe"):
        ai._codex()
    real = tmp_path / "node_modules/@openai/codex/vendor/dummy/bin/codex.exe"
    real.parent.mkdir(parents=True)
    real.touch()
    assert Path(ai._codex()) == real
    monkeypatch.setattr(ai.shutil, "which", lambda _name: r"C:\dummy\codex.EXE")
    assert ai._codex() == r"C:\dummy\codex.EXE"


def test_codex_model_list(codex):
    class Models(ai.Runner):
        def run(self, *_args):
            rows = [
                {"slug": "gpt-dummy", "display_name": "GPT Dummy", "visibility": "list"},
                {"slug": "gpt-an", "display_name": "x", "visibility": "hide"},
                {"slug": "--bad", "display_name": "x", "visibility": "list"},
            ]
            return json.dumps({"models": rows})

    assert ai.codex_models(Models()) == {"gpt-dummy": "GPT Dummy"}
