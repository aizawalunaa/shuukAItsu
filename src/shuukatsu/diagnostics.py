"""Chẩn đoán: log KHÔNG nhạy cảm, chỉ nằm trên máy, mặc định tắt.

Mọi thứ ghi ra đều đi qua `record`. Hàm này không nhận chữ tự do: loại, mã, hệ thống, bước là enum,
exception thì chỉ lấy tên loại và vị trí trong code. Nhờ vậy tên công ty, URL, nội dung trang không
có đường nào vào log. `_clean` (dùng redact) là lớp thứ hai, phòng khi lớp thứ nhất có lỗ hổng.

- logs/events.jsonl: mỗi dòng một sự kiện, chỉ có ngày. Trùng hẳn trong một ngày thì ghi một lần.
- logs/daily.json: số liệu cộng dồn theo ngày, số lần được làm tròn xuống (`coarse`).
- diagnostics.json, nằm ngoài logs: đang bật hay tắt, và lần trước có crash chưa hỏi không.

Module này không mở kết nối mạng nào. Những gì ghi và không ghi: docs/PRIVACY.md, sửa ở đây thì
sửa cả ở đó.
"""

import contextlib
import json
import math
import re
import sys
import threading
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field, replace
from datetime import date, timedelta
from enum import StrEnum
from pathlib import Path
from types import FrameType, TracebackType
from urllib.parse import urlsplit

from . import __version__
from .adapters import ADAPTERS
from .paths import data_dir
from .redact import HIDDEN, redact

KEEP_DAYS = 30
MAX_EVENTS = 2_400_000  # byte. Hai file sự kiện và file số liệu cộng lại vẫn dưới 5 MB
MAX_STACK = 20
LEVELS = (1, 3, 10, 30, 100, 300, 1000)
SHELL = Path(__file__).parent / "ui" / "shell"


class Kind(StrEnum):
    CRASH = "crash"
    ERROR = "error"
    WARNING = "warning"


class System(StrEnum):
    """Loại adapter, không phải công ty."""

    AXOL = "axol"
    IWEB = "iweb"
    SNAR = "snar"
    GENERIC = "generic"

    @classmethod
    def of(cls, url: str) -> "System":
        try:
            host = urlsplit(url).hostname or ""
        except ValueError:
            return cls.GENERIC
        name = next((a.name for a in ADAPTERS if re.fullmatch(a.host, host)), "")
        return cls(name) if name in cls else cls.GENERIC


class Step(StrEnum):
    LOGIN = "login"
    OPEN_PAGE = "open_page"
    READ_MAIL = "read_mail"
    AUTOFILL = "autofill"
    AI_SUMMARY = "ai_summary"


class Code(StrEnum):
    # app
    UNHANDLED = "unhandled_exception"
    START_FAILED = "start_failed"
    SUDDEN_END = "sudden_end"
    QT_FATAL = "qt_fatal"
    QT_CRITICAL = "qt_critical"
    SHELL_SCRIPT = "shell_script_error"
    BACKUP_FAILED = "backup_failed"
    # đăng nhập
    LOGIN_REJECTED = "login_rejected"
    LOGIN_UNSURE = "login_unsure"
    LOGIN_FORM_NOT_FOUND = "login_form_not_found"
    ID_FIELD_NOT_FOUND = "id_field_not_found"
    LOGIN_BUTTON_NOT_FOUND = "login_button_not_found"
    LOGIN_NOT_CLICKED = "login_not_clicked"
    LOGIN_OTHER_ADDRESS = "login_other_address"
    LOGIN_STRAY_FORM = "login_stray_form"
    CAPTCHA = "captcha"
    ONE_TIME_CODE = "one_time_code"
    # mở trang
    OPEN_FAILED = "open_failed"
    PAGE_NOT_LOADED = "page_not_loaded"
    PAGE_CRASHED = "page_crashed"
    MYPAGE_NOT_REACHED = "mypage_not_reached"
    # đọc thư
    MAILBOX_NOT_FOUND = "mailbox_not_found"
    MAILBOX_NOT_OPENED = "mailbox_not_opened"
    MAIL_LIST_NOT_FOUND = "mail_list_not_found"
    MAIL_NOT_OPENED = "mail_not_opened"
    MAIL_INTERRUPTED = "mail_interrupted"
    # điền form đăng ký
    AUTOFILL_FAILED = "autofill_script_error"
    NOTHING_FILLED = "nothing_filled"
    # AI
    AI_NOT_INSTALLED = "ai_not_installed"
    AI_SIGNED_OUT = "ai_signed_out"
    AI_NO_QUOTA = "ai_no_quota"
    AI_OFFLINE = "ai_offline"
    AI_TIMEOUT = "ai_timeout"
    AI_WRONG_MODEL = "ai_wrong_model"
    AI_BAD_ANSWER = "ai_bad_answer"
    AI_FAILED = "ai_failed"


# Site đòi người dùng tự làm, hoặc app chỉ làm được một phần: không phải lỗi hẳn
_WARNINGS = {
    Code.LOGIN_UNSURE,
    Code.LOGIN_OTHER_ADDRESS,
    Code.LOGIN_STRAY_FORM,
    Code.CAPTCHA,
    Code.ONE_TIME_CODE,
    Code.MAILBOX_NOT_FOUND,
    Code.MAIL_NOT_OPENED,
    Code.NOTHING_FILLED,
    Code.AI_NOT_INSTALLED,
    Code.AI_SIGNED_OUT,
    Code.AI_NO_QUOTA,
    Code.AI_OFFLINE,
}

# --- lọc ---
_OURS = "shuukatsu"
_LIBRARIES = sys.stdlib_module_names | {"PySide6", "shiboken6", "keyring", "openpyxl", _OURS}
_MODULE = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", re.A)
_NAME = re.compile(r"<?[A-Za-z_]\w*>?", re.A)
_VERSION = re.compile(r"[0-9][0-9A-Za-z.+-]{0,30}", re.A)
_SCRIPT = re.compile(r"[a-z]+\.js")
_HOME = re.compile(r"[a-z]:[\\/]+users[\\/]+[^\\/\s\"':*?<>|]+", re.I)
_URL = re.compile(r"[a-z][a-z0-9+.-]*://\S+", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"\+?\d[\d() -]{8,}\d")
OTHER = "other"


def _clean(text: str) -> str:
    """Lớp lọc cuối. Tên trong code đi qua đây không đổi gì, test kiểm điều đó."""
    text = re.sub(re.escape(str(Path.home())), "%USERPROFILE%", text, flags=re.I)
    text = _HOME.sub("%USERPROFILE%", redact(text, []))
    for pattern in (_URL, _EMAIL, _PHONE):
        text = pattern.sub("[hidden]", text)
    return text.replace(HIDDEN, "[hidden]").encode("ascii", "replace").decode("ascii")[:120]


def _module(name: object) -> str:
    """Tên module trong code của app hoặc của thư viện đã biết. Không phải đường dẫn file."""
    known = isinstance(name, str) and _MODULE.fullmatch(name) and name.split(".")[0] in _LIBRARIES
    return _clean(name) if known else OTHER


def _function(name: object) -> str:
    return _clean(name) if isinstance(name, str) and _NAME.fullmatch(name) else OTHER


def _error_name(kind: type[BaseException]) -> str:
    """Tên loại lỗi. Loại lạ thì lấy loại cha gần nhất mà app biết."""
    for one in kind.__mro__:
        if _module(one.__module__) != OTHER and _NAME.fullmatch(one.__name__):
            return _clean(one.__name__)
    return OTHER


Place = tuple[str, int, str]  # module, dòng, hàm


def _place(frame: FrameType, line: int) -> Place:
    module = _module(frame.f_globals.get("__name__"))
    if module == OTHER:  # code lạ: không ghi cả tên hàm
        return OTHER, 0, OTHER
    return module, line, _function(frame.f_code.co_name)


def _stack(trace: TracebackType | None) -> tuple[Place, ...]:
    """Chỗ lỗi xảy ra đứng cuối. Không có giá trị biến, không có dòng code, không có đường dẫn."""
    places = []
    while trace is not None:
        places.append(_place(trace.tb_frame, trace.tb_lineno))
        trace = trace.tb_next
    return tuple(places[-MAX_STACK:])


def _caller() -> Place:
    frame = sys._getframe(1)
    while frame.f_back and frame.f_globals.get("__name__") == __name__:
        frame = frame.f_back
    return _place(frame, frame.f_lineno)


# --- một sự kiện ---
def versions() -> dict[str, str]:
    from PySide6.QtCore import qVersion

    windows = sys.getwindowsversion()[:3]  # số bản dựng thật, platform_version trả về số cũ hơn
    return {
        "app": __version__,
        "windows": ".".join(map(str, windows)),
        "python": ".".join(map(str, sys.version_info[:3])),
        "qt": qVersion(),
    }


@dataclass(frozen=True)
class Event:
    """Đúng các trường được phép ghi. Thêm trường thì sửa docs/PRIVACY.md."""

    day: str
    kind: Kind
    code: Code
    system: System | None
    step: Step | None
    retries: int
    error: str  # tên loại exception, trống nếu không có
    module: str
    function: str
    stack: tuple[Place, ...] = ()
    app: str = ""
    windows: str = ""
    python: str = ""
    qt: str = ""

    def line(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=True)

    @classmethod
    def read(cls, line: str) -> "Event | None":
        """Đọc lại một dòng log và kiểm từng trường như lúc ghi. File có thể đã bị sửa tay."""
        try:
            raw = json.loads(line)
            stack = [
                (_module(m), _count(n, 10**6), _function(f)) for m, n, f in raw["stack"][:MAX_STACK]
            ]
            numbers = (raw[name] for name in ("app", "windows", "python", "qt"))
            return cls(
                date.fromisoformat(raw["day"]).isoformat(),
                Kind(raw["kind"]),
                Code(raw["code"]),
                System(raw["system"]) if raw["system"] else None,
                Step(raw["step"]) if raw["step"] else None,
                _count(raw["retries"], 99),
                _function(raw["error"]) if raw["error"] else "",
                _module(raw["module"]),
                _function(raw["function"]),
                tuple(stack),
                *(n if isinstance(n, str) and _VERSION.fullmatch(n) else "" for n in numbers),
            )
        except (ValueError, KeyError, TypeError):
            return None


def _count(value: object, most: int) -> int:
    if type(value) is not int:
        raise TypeError("cần số nguyên")
    return max(0, min(value, most))


def _strict(value: object, kind: type[StrEnum], optional: bool = False) -> None:
    """Chữ có cùng nội dung với enum cũng không nhận, để không ai quen tay truyền chữ vào."""
    if type(value) is not kind and not (optional and value is None):
        raise TypeError(f"cần {kind.__name__}")


# --- số liệu theo ngày ---
def coarse(count: int) -> int:
    """Làm tròn xuống mức gần nhất.

    Cập nhật tất cả mở mỗi công ty một lần, nên số lần chính xác chính là số công ty.
    """
    return max((level for level in LEVELS if level <= count), default=0)


def span(count: int) -> str:
    """Số đã làm tròn thì hiện thành khoảng."""
    low = coarse(count)
    if low in (0, LEVELS[-1]):
        return f"{low}+" if low else "0"
    return f"{low}-{LEVELS[LEVELS.index(low) + 1] - 1}"


@dataclass
class Tally:
    """Một bước của một loại adapter trong một ngày."""

    ok: int = 0
    failed: int = 0
    timed: int = 0
    average: float = 0.0  # giây
    longest: float = 0.0

    @property
    def runs(self) -> int:
        return self.ok + self.failed

    def add(self, ok: bool, seconds: float | None) -> None:
        self.ok += ok
        self.failed += not ok
        if seconds is not None:
            self.timed += 1
            self.average += (seconds - self.average) / self.timed
            self.longest = max(self.longest, seconds)

    def merge(self, other: "Tally") -> None:
        self.ok += other.ok
        self.failed += other.failed
        if other.timed:
            total = self.average * self.timed + other.average * other.timed
            self.timed += other.timed
            self.average = total / self.timed
            self.longest = max(self.longest, other.longest)

    def raw(self) -> dict:
        return {
            "runs": coarse(self.runs),
            "ok": coarse(self.ok),
            "failed": coarse(self.failed),
            "average": round(self.average, 1),
            "longest": round(self.longest, 1),
        }

    @classmethod
    def read(cls, raw: dict) -> "Tally":
        ok, failed = coarse(_count(raw["ok"], 10**6)), coarse(_count(raw["failed"], 10**6))
        average, longest = _seconds(raw["average"]), _seconds(raw["longest"])
        return cls(ok, failed, max(1, ok + failed) if longest else 0, average or 0, longest or 0)


def _seconds(value: object) -> float | None:
    if type(value) not in (int, float) or not math.isfinite(value):
        return None
    return float(max(0, min(value, 3600)))


Days = dict[str, dict[tuple[System, Step], Tally]]


# --- trạng thái ---
@dataclass
class _State:
    folder: Path  # thư mục dữ liệu lúc nạp, đổi thư mục thì nạp lại
    on: bool = False
    asked: bool = False
    crashed: bool = False  # lần trước app crash, chưa hỏi người dùng có báo lỗi không
    days: Days | None = None
    seen: set[str] = field(default_factory=set)  # sự kiện đã ghi hôm nay


_lock = threading.RLock()
_state: _State | None = None
_question = ""  # việc phải hỏi ở lần mở này: consent, crash


def _settings(folder: Path) -> Path:
    return folder / "diagnostics.json"


def _load() -> _State:
    global _state
    home = data_dir()
    if _state is None or _state.folder != home:
        state = _State(home)
        with contextlib.suppress(OSError, ValueError, AttributeError):
            raw = json.loads(_settings(home).read_text(encoding="utf-8"))
            state.on, state.crashed = raw.get("on") is True, raw.get("crashed") is True
            state.asked = True
        _state = state
    return _state


def _save(state: _State) -> None:
    raw = json.dumps({"on": state.on, "crashed": state.crashed})
    with contextlib.suppress(OSError):
        _settings(state.folder).write_text(raw, encoding="utf-8")


def folder() -> Path:
    return data_dir() / "logs"


def _events() -> Path:
    return folder() / "events.jsonl"


def _older_events() -> Path:
    return folder() / "events-old.jsonl"


def _daily() -> Path:
    return folder() / "daily.json"


def is_on() -> bool:
    with _lock:
        return _load().on


def turn(on: bool) -> None:
    """Tắt thì ngừng ghi ngay, log cũ vẫn còn tới khi người dùng xóa hoặc hết hạn."""
    with _lock:
        state = _load()
        state.on, state.asked = on is True, True
        state.crashed = state.crashed and state.on
        _save(state)


def clear() -> None:
    """Xóa hết trong thư mục logs, kể cả log của các bản app cũ."""
    with _lock:
        state = _load()
        for path in folder().glob("*"):
            if path.is_file():
                with contextlib.suppress(OSError):
                    path.unlink()
        state.days, state.seen = {}, set()
        if state.crashed:
            state.crashed = False
            _save(state)


def begin(sudden_end: bool) -> None:
    """Gọi một lần lúc mở app: dọn log quá hạn, ghi lại nếu lần trước app tắt đột ngột."""
    global _question
    with _lock, contextlib.suppress(OSError):
        state = _load()
        _drop_old()
        if not state.asked:
            _question = "consent"
            return
        if not state.on:
            return
        if sudden_end:
            record(Kind.CRASH, Code.SUDDEN_END)
        if sudden_end or state.crashed:
            _question = "crash"
        if state.crashed:  # chỉ hỏi một lần cho mỗi lần crash
            state.crashed = False
            _save(state)


def take_question() -> str:
    """Việc phải hỏi người dùng khi cửa sổ đã hiện. Lấy ra là hết."""
    global _question
    with _lock:
        question, _question = _question, ""
        if question == "consent":  # đã hỏi. Đóng app mà không trả lời thì vẫn là tắt
            turn(False)
        return question


def _first_day() -> str:
    return (date.today() - timedelta(days=KEEP_DAYS)).isoformat()


def _drop_old() -> None:
    """Chỉ bớt đi, không thêm gì. File của bản app cũ thì tính theo ngày sửa cuối."""
    if not folder().is_dir():
        return
    first = _first_day()
    for path in (_events(), _older_events()):
        if path.exists():
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            kept = [one for one in lines if (event := Event.read(one)) and event.day >= first]
            if not kept:
                path.unlink()
            elif len(kept) < len(lines):
                path.write_text("".join(f"{one}\n" for one in kept), encoding="utf-8")
    if _daily().exists():
        days = _read_days()
        if kept_days := {day: found for day, found in days.items() if day >= first}:
            if len(kept_days) < len(days):
                _write_days(kept_days)
        else:
            _daily().unlink()
    ours = {_events(), _older_events(), _daily()}
    for path in folder().glob("*"):
        if path not in ours and path.is_file():
            if date.fromtimestamp(path.stat().st_mtime).isoformat() < first:
                path.unlink()


# --- ghi ---
def record(
    kind: Kind,
    code: Code,
    *,
    system: System | None = None,
    step: Step | None = None,
    error: BaseException | None = None,
    retries: int = 0,
    script: tuple[str, int] | None = None,
) -> None:
    """Đường ghi duy nhất. Sai kiểu thì bỏ cả sự kiện, không bao giờ làm hỏng app.

    error: chỉ lấy tên loại và vị trí, không đọc nội dung lỗi.
    script: (tên file, dòng) của lỗi JavaScript trong vỏ, chỉ nhận file có thật trong shell/.
    """
    with contextlib.suppress(Exception), _lock:
        state = _load()
        if not state.on:
            return
        _strict(kind, Kind)
        _strict(code, Code)
        _strict(system, System, optional=True)
        _strict(step, Step, optional=True)
        stack = _stack(error.__traceback__) if isinstance(error, BaseException) else ()
        module, _line, function = (
            next((one for one in reversed(stack) if one[0].split(".")[0] == _OURS), None)
            or _caller()
        )
        if script is not None:
            name, line = script
            if not (_SCRIPT.fullmatch(name) and (SHELL / name).is_file()):
                raise ValueError("không phải file của vỏ")
            stack = ((f"{_OURS}.ui.shell.{name.removesuffix('.js')}", _count(line, 10**6), OTHER),)
        event = Event(
            date.today().isoformat(),
            kind,
            code,
            system,
            step,
            _count(retries, 99),
            _error_name(type(error)) if isinstance(error, BaseException) else "",
            module,
            function,
            stack,
            **versions(),
        )
        if kind is Kind.CRASH and code is not Code.SUDDEN_END and not state.crashed:
            state.crashed = True  # lần mở sau sẽ hỏi
            _save(state)
        _append(state, event.line())


def _append(state: _State, line: str) -> None:
    today = date.today().isoformat()
    if not state.seen and _events().exists():
        lines = _events().read_text(encoding="utf-8", errors="replace").splitlines()
        state.seen = {one for one in lines if today in one[:40]}
    if line in state.seen:
        return
    state.seen.add(line)
    path = _events()
    path.parent.mkdir(exist_ok=True)
    if path.exists() and path.stat().st_size + len(line) + 1 > MAX_EVENTS:
        path.replace(_older_events())
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.write(f"{line}\n")


def succeeded(system: System, step: Step, seconds: float | None = None) -> None:
    _measure(system, step, True, seconds)


def failed(
    system: System,
    step: Step,
    code: Code,
    *,
    seconds: float | None = None,
    retries: int = 0,
    error: BaseException | None = None,
) -> None:
    """Một bước hỏng: vừa cộng vào số liệu, vừa ghi thành sự kiện."""
    kind = Kind.WARNING if code in _WARNINGS else Kind.ERROR
    record(kind, code, system=system, step=step, error=error, retries=retries)
    _measure(system, step, False, seconds)


def _measure(system: System, step: Step, ok: bool, seconds: float | None) -> None:
    with contextlib.suppress(Exception), _lock:
        state = _load()
        if not state.on:
            return
        _strict(system, System)
        _strict(step, Step)
        if state.days is None:
            state.days = _read_days()
        today = state.days.setdefault(date.today().isoformat(), {})
        today.setdefault((system, step), Tally()).add(ok, _seconds(seconds))
        folder().mkdir(exist_ok=True)
        _write_days(state.days)


def _write_days(days: Days) -> None:
    raw: dict[str, dict] = {}
    for day, found in days.items():
        for (system, step), tally in found.items():
            raw.setdefault(day, {}).setdefault(system.value, {})[step.value] = tally.raw()
    _daily().write_text(json.dumps(raw, indent=1), encoding="utf-8")


def _read_days() -> Days:
    days: Days = {}
    try:
        raw = json.loads(_daily().read_text(encoding="utf-8"))
        for day, systems in raw.items():
            days[date.fromisoformat(day).isoformat()] = {
                (System(system), Step(step)): Tally.read(tally)
                for system, steps in systems.items()
                for step, tally in steps.items()
            }
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}
    return days


# --- đọc lại, để hiện và để làm bản báo lỗi ---
def _recent(days: Iterable[str], count: int) -> list[str]:
    first = (date.today() - timedelta(days=count - 1)).isoformat()
    return [day for day in days if day >= first]


def events(days: int = 7) -> list[Event]:
    """Mới nhất đứng đầu."""
    with _lock:
        found = []
        for path in (_older_events(), _events()):
            with contextlib.suppress(OSError):
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
                found += [event for line in lines if (event := Event.read(line))]
        return [e for e in reversed(found) if _recent([e.day], days)]


def totals(days: int = 7) -> dict[tuple[System, Step], Tally]:
    """Cộng số đã làm tròn, nên kết quả là "ít nhất chừng này"."""
    with _lock:
        everything = _read_days()
        found: dict[tuple[System, Step], Tally] = {}
        for day in _recent(everything, days):
            for key, tally in everything[day].items():
                if key in found:
                    found[key].merge(tally)
                else:
                    found[key] = replace(tally)
        return found


def raw_text(most: int = 300) -> str:
    """Đúng những gì nằm trong file, để người dùng tự xem. Dài quá thì chỉ lấy các dòng cuối."""
    with _lock:
        parts = []
        for path in (_older_events(), _events(), _daily()):
            with contextlib.suppress(OSError):
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
                parts.append("\n".join([f"# {path.name}", *lines[-most:]]))
        return "\n\n".join(parts)
