"""Chẩn đoán và báo lỗi: chỉ ghi các trường được phép, tắt thì không ghi gì, không mở mạng."""

import ast
import json
import re
import socket
import sys
import threading
import tomllib
from dataclasses import fields
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from shuukatsu import __version__, ai, autofill, diagnostics, errors, i18n, report
from shuukatsu.adapters import ADAPTERS, GENERIC
from shuukatsu.diagnostics import Code, Event, Kind, Step, System, Tally

ROOT = Path(__file__).parents[1]
PRIVATE = {
    "công ty": "株式会社ダミー商事",
    "email": "dummy.taro@example.co.jp",
    "điện thoại": "090-1234-5678",
    "login ID": "dummy-login-7788",
    "mật khẩu": "dummy-pw-9900",
    "URL": "https://dummy-corp.example.jp/mypage/top?token=dummytoken12345",
    "domain": "dummy-corp.example.jp",
    "đường dẫn": "C:/Users/dummytaro/Documents/dummy.txt",
    "đường dẫn Windows": r"C:\Users\dummytaro\AppData\dummy.txt",
    "thư": "【重要】一次面接のご案内 dummy様",
}
# Mẩu nhỏ của các giá trị trên, để che một nửa cũng bị bắt
PIECES = (*PRIVATE.values(), "ダミー", "dummy", "taro", "example", "090", "5678", "7788", "面接")
TODAY = date.today().isoformat()


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*_args, **_kwargs):
        raise AssertionError("có kết nối mạng")

    for name in ("connect", "connect_ex", "sendto"):
        monkeypatch.setattr(socket.socket, name, refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


@pytest.fixture
def on(data):
    diagnostics.turn(True)


def written(data) -> str:
    """Mọi byte phần chẩn đoán đã để lại trên đĩa."""
    files = [data / "diagnostics.json", *(data / "logs").glob("*")]
    return "\n".join(f.read_text(encoding="utf-8") for f in files if f.exists())


def everything(data) -> str:
    title, body = report.build()
    url = report.issue_url(title, body)[0]
    shown = "\n".join(part for values in parse_qs(url).values() for part in values)
    return "\n".join([written(data), title, body, url, shown, diagnostics.raw_text()])


def raised(error: BaseException) -> BaseException:
    try:
        raise error
    except type(error) as caught:
        return caught


# --- không có dữ liệu cá nhân ---
@pytest.mark.parametrize("value", PRIVATE.values(), ids=PRIVATE.keys())
def test_private_values_never_reach_the_log(data, on, value):
    diagnostics.record(Kind.ERROR, Code.UNHANDLED, error=raised(ValueError(value)))
    # Tên loại lỗi, tên hàm, tên module cũng có thể do người khác đặt
    strange = type(value, (RuntimeError,), {"__module__": value})
    diagnostics.record(Kind.ERROR, Code.UNHANDLED, error=raised(strange(value)))
    code = compile("def broken():\n    raise KeyError(secret)\nbroken()", value, "exec")
    try:
        exec(code, {"__name__": value, "secret": value})
    except KeyError as error:
        error.add_note(value)
        diagnostics.record(Kind.ERROR, Code.UNHANDLED, error=error)
        diagnostics.failed(System.AXOL, Step.LOGIN, Code.LOGIN_REJECTED, error=error)
    # Đưa thẳng chữ vào từng tham số: cả sự kiện bị bỏ
    diagnostics.record(value, Code.UNHANDLED)
    diagnostics.record(Kind.ERROR, value)
    diagnostics.record(Kind.ERROR, Code.UNHANDLED, system=value)
    diagnostics.record(Kind.ERROR, Code.UNHANDLED, step=value)
    diagnostics.record(Kind.ERROR, Code.UNHANDLED, retries=value)
    diagnostics.record(Kind.ERROR, Code.UNHANDLED, error=value)
    diagnostics.record(Kind.ERROR, Code.UNHANDLED, script=(value, 1))
    diagnostics.record(Kind.ERROR, Code.UNHANDLED, script=("forms.js", value))
    diagnostics.succeeded(value, Step.LOGIN, 1.0)
    diagnostics.succeeded(System.AXOL, value, 1.0)
    diagnostics.succeeded(System.AXOL, Step.LOGIN, value)
    diagnostics.failed(System.of(value), Step.OPEN_PAGE, Code.OPEN_FAILED, seconds=value)

    text = everything(data)
    assert "ValueError" in text and "RuntimeError" in text and "KeyError" in text
    for piece in (*PIECES, Path.home().name):
        assert piece.lower() not in text.lower(), piece


def test_a_hand_edited_log_is_checked_again(data, on):
    """Bản báo lỗi đọc từ file, nên chữ lạ trong file cũng không được lọt ra."""
    diagnostics.record(Kind.ERROR, Code.UNHANDLED, error=raised(ValueError("dummy")))
    path = data / "logs" / "events.jsonl"
    good = json.loads(path.read_text(encoding="utf-8"))
    for name in good:
        for value in PRIVATE.values():
            bad = good | {name: value}
            with path.open("a", encoding="utf-8") as file:
                file.write(
                    json.dumps(bad) + "\n" + json.dumps(good | {"stack": [[value, 1, value]]})
                )
                file.write(f"\n{value}\n")
    daily = {value: {value: {value: value}} for value in PRIVATE.values()}
    (data / "logs" / "daily.json").write_text(json.dumps(daily), encoding="utf-8")
    title, body = report.build()
    for piece in PIECES:
        assert piece not in title + body, piece


def test_the_second_filter_works_alone():
    for value in PRIVATE.values():
        cleaned = diagnostics._clean(f"x {value} y")
        for piece in ("example.co", "dummytaro", "090", "ダミー", "面接", "dummytoken", "/mypage"):
            assert piece not in cleaned
    home = diagnostics._clean(str(Path.home() / "a.py"))
    assert home.startswith("%USERPROFILE%")


def test_names_from_our_code_pass_unchanged():
    """Lớp lọc cuối không được làm hỏng stack trace."""
    package = ROOT / "src" / "shuukatsu"
    for path in package.rglob("*.py"):
        parts = path.relative_to(package.parent).with_suffix("").parts
        module = ".".join(parts).removesuffix(".__init__")
        assert diagnostics._module(module) == module
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef | ast.ClassDef):
                assert diagnostics._function(node.name) == node.name


def test_only_the_allowed_fields_are_written(data, on):
    diagnostics.failed(System.IWEB, Step.READ_MAIL, Code.MAIL_INTERRUPTED, seconds=2, retries=1)
    line = json.loads((data / "logs" / "events.jsonl").read_text(encoding="utf-8"))
    names = {"day", "kind", "code", "system", "step", "retries", "error", "module", "function"}
    assert set(line) == names | {"stack", "app", "windows", "python", "qt"}
    assert set(line) == {f.name for f in fields(Event)}
    assert line["day"] == TODAY and line["module"] == "other"
    daily = json.loads((data / "logs" / "daily.json").read_text(encoding="utf-8"))
    tally = daily[TODAY]["iweb"]["read_mail"]
    assert tally == {"runs": 1, "ok": 0, "failed": 1, "average": 2.0, "longest": 2.0}


def test_no_time_of_day_is_written(data, on):
    diagnostics.record(Kind.ERROR, Code.UNHANDLED, error=raised(ValueError("dummy")))
    assert not re.search(r"\d\d:\d\d", written(data))


def test_number_of_companies_cannot_be_read_from_the_counts(data, on):
    for _ in range(17):
        diagnostics.succeeded(System.AXOL, Step.LOGIN, 1.0)
    for _ in range(17):  # mỗi công ty một lỗi giống nhau
        diagnostics.failed(System.AXOL, Step.LOGIN, Code.CAPTCHA)
    text = everything(data)
    assert "17" not in re.sub(r"\d+(\.\d+)+", "", text) and "34" not in text
    assert len((data / "logs" / "events.jsonl").read_text(encoding="utf-8").splitlines()) == 1
    assert "axol / login: runs 10-29, ok 10-29, failed 10-29" in report.build()[1]


@pytest.mark.parametrize(
    ("count", "shown"),
    [(0, "0"), (1, "1-2"), (2, "1-2"), (3, "3-9"), (29, "10-29"), (30, "30-99"), (5000, "1000+")],
)
def test_counts_are_shown_as_ranges(count, shown):
    assert diagnostics.span(count) == shown


# --- công tắc, xóa ---
def test_off_writes_not_a_single_byte(data, qapp):
    from PySide6.QtCore import QtMsgType

    from shuukatsu.paths import data_dir

    def busy():
        error = raised(ValueError("dummy"))
        diagnostics.record(Kind.CRASH, Code.UNHANDLED, error=error)
        diagnostics.succeeded(System.AXOL, Step.LOGIN, 1.0)
        diagnostics.failed(System.AXOL, Step.LOGIN, Code.LOGIN_REJECTED, error=error)
        errors.hook(type(error), error, error.__traceback__)
        errors._on_qt_message(QtMsgType.QtFatalMsg, None, "dummy")

    data_dir()
    busy()  # chưa từng hỏi thì cũng là tắt
    diagnostics.begin(sudden_end=True)
    assert list(data.iterdir()) == []
    assert diagnostics.take_question() == "consent"

    diagnostics.turn(True)
    busy()
    diagnostics.turn(False)
    before = {f: f.read_bytes() for f in data.rglob("*") if f.is_file()}
    assert len(before) == 3
    busy()
    diagnostics.begin(sudden_end=True)
    assert {f: f.read_bytes() for f in data.rglob("*") if f.is_file()} == before
    assert diagnostics.take_question() == ""


def test_clear_leaves_an_empty_folder(data, on):
    diagnostics.failed(System.AXOL, Step.LOGIN, Code.LOGIN_REJECTED, seconds=1)
    (data / "logs" / "crash.log").write_text("dummy", encoding="utf-8")  # của bản app cũ
    diagnostics.clear()
    assert list((data / "logs").iterdir()) == []
    assert diagnostics.events() == [] and diagnostics.totals() == {}
    assert "none recorded" in report.build()[1]
    diagnostics.failed(System.AXOL, Step.LOGIN, Code.LOGIN_REJECTED, seconds=1)
    assert (
        len(diagnostics.events()) == 1 and diagnostics.totals()[System.AXOL, Step.LOGIN].runs == 1
    )


def test_consent_is_asked_once_and_silence_means_off(data):
    diagnostics.begin(False)
    assert diagnostics.take_question() == "consent" and diagnostics.take_question() == ""
    diagnostics.begin(False)
    assert diagnostics.take_question() == "" and not diagnostics.is_on()


def test_a_sudden_end_is_asked_once(data, on):
    diagnostics.begin(sudden_end=True)
    assert diagnostics.take_question() == "crash" and diagnostics.take_question() == ""
    assert [e.code for e in diagnostics.events()] == [Code.SUDDEN_END]
    diagnostics.begin(sudden_end=False)
    assert diagnostics.take_question() == ""


def test_a_failed_start_is_asked_next_time(data, on):
    diagnostics.record(Kind.CRASH, Code.START_FAILED, error=raised(OSError("dummy")))
    diagnostics.begin(sudden_end=False)
    assert diagnostics.take_question() == "crash"
    diagnostics.begin(sudden_end=False)
    assert diagnostics.take_question() == ""


# --- dung lượng, thời hạn ---
def test_log_stays_under_five_megabytes(data, on, monkeypatch):
    small, real = 20_000, diagnostics.MAX_EVENTS
    monkeypatch.setattr(diagnostics, "MAX_EVENTS", small)
    for retries in range(100):
        for code in Code:
            diagnostics.record(Kind.ERROR, code, retries=retries)
            assert sum(f.stat().st_size for f in (data / "logs").iterdir()) <= 2 * small
    names = {f.name for f in (data / "logs").iterdir()}
    assert names == {"events.jsonl", "events-old.jsonl"}
    # Số liệu: nhiều nhất mỗi ngày một dòng cho mỗi cặp hệ thống, bước
    first = date.today() - timedelta(days=diagnostics.KEEP_DAYS)
    longest = Tally(10**6, 10**6, 1, 3599.9, 3599.9)
    pairs = {(system, step): longest for system in System for step in Step}
    days = {
        (first + timedelta(days=n)).isoformat(): pairs for n in range(diagnostics.KEEP_DAYS + 1)
    }
    diagnostics._write_days(days)
    most = 2 * real + (data / "logs" / "daily.json").stat().st_size
    assert most <= 5_000_000


def test_old_records_are_deleted(data, on):
    diagnostics.failed(System.AXOL, Step.LOGIN, Code.LOGIN_REJECTED, seconds=1)
    events, daily = data / "logs" / "events.jsonl", data / "logs" / "daily.json"
    line, tallies = events.read_text(encoding="utf-8"), daily.read_text(encoding="utf-8")
    kept, gone = (date.today() - timedelta(days=n) for n in (30, 31))
    for path, text in ((events, line), (daily, tallies)):
        path.write_text(text.replace(TODAY, gone.isoformat()), encoding="utf-8")
    diagnostics.begin(False)
    assert list((data / "logs").iterdir()) == []
    for path, text in ((events, line), (daily, tallies)):
        path.write_text(text.replace(TODAY, kept.isoformat()), encoding="utf-8")
    diagnostics.begin(False)
    assert kept.isoformat() in events.read_text(encoding="utf-8")
    assert kept.isoformat() in daily.read_text(encoding="utf-8")
    assert diagnostics.events() == [] and len(diagnostics.events(31)) == 1  # báo lỗi chỉ lấy 7 ngày


def test_same_error_is_written_once_a_day(data, on, monkeypatch):
    error = raised(ValueError("dummy"))
    for _ in range(3):
        diagnostics.record(Kind.ERROR, Code.UNHANDLED, error=error)
        monkeypatch.setattr(diagnostics, "_state", None)  # như mở lại app
    assert len(diagnostics.events()) == 1


# --- bắt lỗi toàn cục ---
def test_every_kind_of_crash_is_caught(data, on, monkeypatch, capfd):
    from PySide6.QtCore import QtMsgType, qCritical, qInstallMessageHandler

    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    monkeypatch.setattr(errors, "listener", None)
    errors.watch()
    try:
        error = raised(ZeroDivisionError("dummy"))
        sys.excepthook(type(error), error, error.__traceback__)
        thread = threading.Thread(target=lambda: [].pop())
        thread.start()
        thread.join()
        qCritical("dummy https://dummy.example.jp")
        errors._on_qt_message(QtMsgType.QtFatalMsg, None, "dummy")
    finally:
        qInstallMessageHandler(None)
    found = {(e.kind, e.code, e.error) for e in diagnostics.events()}
    assert found == {
        (Kind.ERROR, Code.UNHANDLED, "ZeroDivisionError"),
        (Kind.ERROR, Code.UNHANDLED, "IndexError"),
        (Kind.ERROR, Code.QT_CRITICAL, ""),
        (Kind.CRASH, Code.QT_FATAL, ""),
    }
    assert "dummy" not in written(data)


def test_stack_has_places_but_no_values(data, on):
    try:
        ai.Gemini._parse('{"status": "dummy-secret"}')
    except ai.AIError as error:
        diagnostics.record(Kind.ERROR, Code.UNHANDLED, error=error)
    event = diagnostics.events()[0]
    assert event.module == "shuukatsu.ai" and event.function == "_parse"
    assert event.stack[-1][0] == "shuukatsu.ai" and event.stack[-1][1] > 0
    assert event.stack[0] == ("other", 0, "other")  # code lạ, ở đây là chính test này
    assert "dummy" not in written(data) and ".py" not in written(data)


# --- enum khớp với code ---
def test_enum_matches_the_adapters():
    assert {s.value for s in System} == {a.name for a in (*ADAPTERS, GENERIC)}
    assert System.of("https://axol.jp/zw/s/dummy_28/mypage/login") is System.AXOL
    assert System.of("https://dummy.example.jp/") is System.GENERIC
    assert System.of("https://[dummy") is System.GENERIC


def test_version_matches_the_project():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["version"] == __version__


@pytest.mark.parametrize(
    ("message", "code"),
    [
        ("Hết lượt dùng dummy", Code.AI_NO_QUOTA),
        ("Tài khoản API đã hết tiền.", Code.AI_NO_QUOTA),
        ("API key không đúng hoặc không có quyền (mã 401).", Code.AI_SIGNED_OUT),
        ("Không kết nối được tới dummy.example.jp.", Code.AI_OFFLINE),
        ("AI không trả lời sau 60 giây.", Code.AI_TIMEOUT),
        ("Không tìm thấy lệnh `agy` trên máy.", Code.AI_NOT_INSTALLED),
        ("claude trả về kết quả không đọc được.", Code.AI_BAD_ANSWER),
        ("dummy", Code.AI_FAILED),
    ],
)
def test_ai_errors_become_codes(message, code):
    assert ai.code_of(ai.AIError(message)) is code


def test_autofill_problem_becomes_a_code():
    page = {"form": True, "fields": 4, "filled": 0, "empty": 4}
    assert autofill.problem({"error": "dummy"}) is Code.AUTOFILL_FAILED
    assert autofill.problem(page) is Code.NOTHING_FILLED
    assert autofill.problem(page | {"filled": 2}) is None


# --- bản báo lỗi, địa chỉ issue ---
def test_report_says_which_adapter_failed_at_which_step(data, on):
    diagnostics.succeeded(System.AXOL, Step.OPEN_PAGE, 1.5)
    error = raised(ValueError("dummy"))
    diagnostics.failed(System.SNAR, Step.AUTOFILL, Code.AUTOFILL_FAILED, seconds=2, error=error)
    title, body = report.build()
    assert title == "Bug: snar / autofill / autofill_script_error"
    assert f"app {__version__}, windows " in body and "exception ValueError" in body
    assert "- axol / open_page: runs 1-2, ok 1-2, failed 0, average 1.5s, longest 1.5s" in body
    assert body.isascii()


def test_issue_url(data, on):
    body = "a b\n& = # % + ? 日本語 Tiếng Việt\n"
    url, cut = report.issue_url("  tiêu đề\n& x ", body)
    parts = urlsplit(url)
    assert not cut and url.isascii() and " " not in url
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == (
        "https://github.com/aizawalunaa/shuukAItsu/issues/new"
    )
    assert parts.fragment == "" and parse_qs(parts.query, strict_parsing=True) == {
        "template": ["bug_report.yml"],
        "title": ["tiêu đề & x"],
        "diagnostics": [body],
    }


def body_of(url: str) -> str:
    return parse_qs(urlsplit(url).query)["diagnostics"][0]


def test_long_report_loses_the_far_end_of_the_stack_first(data, on):
    stack = "".join(f"{report.AT}shuukatsu.dummy{n}:1 run\n" for n in range(300))
    body = f"first line\n{stack}Runs in the last 7 days\n- axol / login"
    url, cut = report.issue_url("Bug", body)
    kept = body_of(url)
    assert cut and len(kept) <= report.MAX_BODY and len(url) <= report.MAX_URL
    assert "dummy0:1" in kept and "dummy299:1" not in kept  # chỗ lỗi xảy ra đứng đầu
    assert "- axol / login" in kept and kept.endswith("[shortened]")


@pytest.mark.parametrize("body", ["日本語" * 5000, "a" * 20000, "\n" * 9000, "%&\n😀" * 3000])
def test_url_never_passes_the_limit(body):
    url, cut = report.issue_url("dummy " * 100, body)
    assert cut and len(url) <= report.MAX_URL and len(body_of(url)) <= report.MAX_BODY
    assert body_of(url).endswith("[shortened]")


def test_nothing_here_can_open_a_connection():
    """Hai module này không import thứ gì nói chuyện được với mạng, không có token GitHub."""
    allowed = {"urllib.parse"}
    for name in ("diagnostics", "report", "errors", "recovery"):
        text = (ROOT / "src" / "shuukatsu" / f"{name}.py").read_text(encoding="utf-8")
        used = set()
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Import):
                used |= {alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                used.add(node.module or "")
        for module in used - allowed:
            assert module.split(".")[0] not in {
                "socket", "http", "urllib", "ssl", "ftplib", "smtplib", "requests", "httpx",
                "subprocess", "asyncio", "webbrowser",
            }  # fmt: skip
            assert "Network" not in module and "WebEngine" not in module


# --- mẫu issue và tài liệu ---
def test_issue_template_has_the_fields_the_app_fills():
    folder = ROOT / ".github" / "ISSUE_TEMPLATE"
    text = (folder / report.TEMPLATE).read_text(encoding="utf-8")
    ids = re.findall(r"^\s+id: (\S+)$", text, re.M)
    assert ids.count(report.FIELD) == 1 and "doing" in ids
    assert (folder / "config.yml").exists()


def test_privacy_page_matches_the_code():
    text = (ROOT / "docs" / "PRIVACY.md").read_text(encoding="utf-8")
    for language in i18n.LANGUAGES.values():
        assert f"\n## {language}\n" in text
    parts = re.split(r"\n## ", text)[1:]
    assert len(parts) == 3
    for part in parts:
        for name in (*(f.name for f in fields(Event)), *Step, *System, *Tally().raw()):
            assert f"`{name}`" in part, name
        for name in ("events.jsonl", "events-old.jsonl", "daily.json", "diagnostics.json"):
            assert name in part
        assert f"{diagnostics.KEEP_DAYS} " in part and "5 MB" in part
    assert "docs/PRIVACY.md" in (ROOT / "README.md").read_text(encoding="utf-8")
