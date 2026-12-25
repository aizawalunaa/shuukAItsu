"""Phần gọi AI dùng chung cho ngăn chat, nút Cập nhật tất cả và Cài đặt."""

import difflib
import json
import time
from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, Signal

from .. import ai, diagnostics, digest, person, prompt, vault
from ..ai import (
    DEFAULT_GEMINI_MODEL,
    DEFAULT_PROVIDER,
    TIMEOUT,
    AIError,
    Runner,
    make_provider,
)
from ..ai_api import host
from ..diagnostics import Code, Kind, Step, System
from ..news import fingerprint
from ..store import Account, Event, Store


class _Signals(QObject):
    done = Signal(int, str)  # account_id, câu trả lời
    failed = Signal(int, str)


KNOWN_NEWS = 30  # số tin cũ gửi kèm để AI không báo lại


class Job(QRunnable):
    """Chạy ở luồng phụ. Nối signal vào phương thức của QObject để kết quả về luồng giao diện."""

    def __init__(
        self,
        account_id: int,
        provider,
        prompt: str,
        runner: Runner,
        read: Callable[[str], dict | None] | None = None,
        system: System | None = None,
    ):
        """read: đọc câu trả lời, None là sai mẫu và sẽ được hỏi lại một lần.

        system: chỉ đưa khi đây là lần tóm tắt, để phần chẩn đoán đếm và đo thời gian.
        """
        super().__init__()
        self.setAutoDelete(False)
        self.signals = _Signals()
        self.runner = runner
        self._account_id, self._provider, self._prompt = account_id, provider, prompt
        self._system = system
        self._usable = (lambda raw: read(raw) is not None) if read else (lambda _raw: True)

    def _note(self, code: Code | None, begun: float, asked_again: bool = False) -> None:
        if self._system is None or self.runner.cancelled:
            return
        seconds, step = time.monotonic() - begun, Step.AI_SUMMARY
        if code is None:
            diagnostics.succeeded(self._system, step, seconds)
        else:
            diagnostics.failed(self._system, step, code, seconds=seconds, retries=int(asked_again))

    def run(self) -> None:
        begun = time.monotonic()
        try:
            answer = ai.ask(self._provider, self._prompt, self.runner, self._usable)
            usable = self._usable(answer)
            self._note(None if usable else Code.AI_BAD_ANSWER, begun, asked_again=not usable)
        except AIError as error:
            self._note(ai.code_of(error), begun, isinstance(error, ai.Flaky))
            self.signals.failed.emit(self._account_id, str(error))
        except Exception as error:  # lỗi AI không được làm hỏng app
            step = Step.AI_SUMMARY if self._system else None
            diagnostics.record(
                Kind.ERROR, Code.AI_FAILED, system=self._system, step=step, error=error
            )
            self.signals.failed.emit(self._account_id, f"Lỗi khi gọi AI: {type(error).__name__}")
        else:
            self.signals.done.emit(self._account_id, answer)


class _Found(QObject):
    done = Signal(object)  # dict model, hoặc None nếu không lấy được


class LoadModels(QRunnable):
    """Hỏi agy hoặc codex có những model nào."""

    def __init__(self, runner: Runner, provider: str = "gemini"):
        super().__init__()
        self.setAutoDelete(False)
        self.signals, self._runner, self._provider = _Found(), runner, provider

    def run(self) -> None:
        try:
            ask = ai.codex_models if self._provider == "codex" else ai.gemini_models
            models = ask(self._runner)
        except Exception:  # chưa cài, chưa đăng nhập, mất mạng: vẫn dùng danh sách cũ
            models = None
        self.signals.done.emit(models or None)


def closest_model(old: str, models: dict[str, str]) -> str:
    """agy đổi tên hoặc bỏ model đang dùng: lấy tên giống nhất, không có thì về mặc định."""
    if near := difflib.get_close_matches(old, models, 1, 0.8):
        return near[0]
    return DEFAULT_GEMINI_MODEL if DEFAULT_GEMINI_MODEL in models else next(iter(models))


def chosen_provider(store: Store):
    name = store.get_setting("ai_provider", DEFAULT_PROVIDER)
    address = store.get_setting("api_url")
    return make_provider(
        name, store.get_setting(f"{name}_model"), address, lambda: vault.get_ai_key(host(address))
    )


def make_runner(store: Store) -> Runner:
    return Runner(int(store.get_setting("ai_timeout", str(TIMEOUT))))


def secrets_of(account: Account) -> list[str] | None:
    """Những chuỗi phải lọc. None nếu không đọc được mật khẩu: khi đó không gửi, không lưu gì."""
    try:
        return [account.login_id, vault.get_password(account.id) or ""]
    except Exception:
        return None


def hidden_words(store: Store, account: Account) -> list[str] | None:
    """Như secrets_of, thêm thông tin cá nhân trong hồ sơ. Dùng cho mọi thứ gửi AI."""
    secrets = secrets_of(account)
    return None if secrets is None else secrets + person.private_words(person.load(store))


def everyones_hidden_words(store: Store) -> list[str] | None:
    """Hỏi về mọi công ty thì phải lọc ID, mật khẩu của mọi công ty. Thiếu một cái là không gửi."""
    words = person.private_words(person.load(store))
    for account in store.accounts():
        secrets = secrets_of(account)
        if secrets is None:
            return None
        words = words + secrets
    return words


def summary_mark(text: str) -> str:
    """Dấu của nội dung đã tóm tắt. Đổi prompt thì lần cập nhật sau AI đọc lại mọi công ty.

    Không có khối: bản tóm tắt giữ việc của cả hai khối, lúc hiện mới lọc.
    """
    return f"{fingerprint(text)}-{prompt.SUMMARY}"


def already_told(store: Store, account_id: int) -> dict:
    """Những gì người dùng đã được báo, để AI chỉ viết tin mới và nhận ra hạn bị dời."""
    today = f"{prompt.now_in_japan():%Y-%m-%d}"
    events = [
        {"so": e.id, "viec": e.title, "loai": e.kind, "ngay": e.day, "gio": e.time}
        for e in store.events(account_id)
        if e.day >= today
    ]
    told = [json.loads(s.data) for s in store.summaries(account_id) if s.data]
    news = [i["y"] for old in told for i in old["tin"]] + [
        i["viec"] for old in told for i in old["can_lam"]
    ]
    return {"su_kien": events, "tin": list(dict.fromkeys(news))[:KNOWN_NEWS]}


def save_summary(
    store: Store,
    account_id: int,
    title: str,
    label: str,
    raw: str,
    pages: dict[str, str],
    mark: str = "",
    opened: list[str] = (),
) -> list[Event] | None:
    """Kiểm rồi lưu bản tóm tắt, sự kiện, gợi ý bước. Trả về các sự kiện mới.

    pages: chữ đã gửi cho AI, để kiểm câu gốc. opened: tên các thư app đã mở.
    AI trả lời sai mẫu thì trả về None, không lưu gì, để lần cập nhật sau hỏi lại trang này.
    """
    found = digest.read_summary(raw)
    if found is None:
        return None
    checked = digest.check(found, pages, prompt.now_in_japan().date())
    checked["thu"] = list(opened)
    before = [json.loads(s.data) for s in store.summaries(account_id) if s.data]
    events = digest.events_of(checked)
    added = store.add_events(account_id, events, find_moves=True)
    if before:  # lần đầu thì cái gì cũng mới, không cần ghi
        told = {i[key] for old in before for i in old["can_lam"] for key in ("viec", "goc")}
        for item, event in zip(checked["su_kien"], events, strict=True):
            item["moi"] = any(event is one for one in added)
        for item in checked["can_lam"]:
            item["moi"] = item["viec"] not in told and (not item["goc"] or item["goc"] not in told)
    data = json.dumps(checked, ensure_ascii=False)
    store.add_summary(account_id, title, label, digest.render(checked), data)
    store.suggest_stage(account_id, checked["buoc"])
    if mark:
        store.mark_summarized(account_id, mark)
        status = checked["tinh_trang"]
        store.update(account_id, status_bun=status["bun"], status_ri=status["ri"])
    return added
