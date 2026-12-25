"""Cập nhật tất cả: mở mỗi lúc hai công ty, đọc trang đầu và thư mới, nhờ AI tóm tắt.

Chỉ mở URL đã lưu và dùng đúng luồng tự đăng nhập như khi người dùng bấm vào công ty.
Gặp CAPTCHA, mã xác minh, đồng ý điều khoản lần đầu, đăng nhập thất bại thì ghi lại rồi đi tiếp.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from urllib.parse import urlsplit

from PySide6.QtCore import QObject, QThreadPool, QTimer, Signal

from .. import diagnostics, scan
from ..adapters import GENERIC, find_adapter
from ..ai import Page
from ..autologin import LOGGING_IN, MAX_FAILS
from ..diagnostics import Code, Step
from ..digest import read_summary
from ..mailbox import Reading
from ..prompt import Prompt, build_summary
from ..redact import redact
from ..store import Account, Store
from ..view import View
from .ai_job import (
    Job,
    already_told,
    chosen_provider,
    hidden_words,
    make_runner,
    save_summary,
    summary_mark,
)
from .browser import CompanySession
from .mail_reader import MailReader

AT_ONCE = 2  # số công ty mở cùng lúc
COMPANY_TIMEOUT = 60
STUCK_AFTER = 4  # một thông báo đứng yên chừng này giây thì coi là đang chờ người dùng
AI_AT_ONCE = 2
BREATH_MS = 60  # nghỉ giữa hai lần mở, đủ để giao diện vẽ vài khung hình
NOTHING_NEW = "Không có gì mới."


@dataclass
class Outcome:
    account_id: int
    company: str
    text: str
    attention: bool = False  # người dùng cần tự xử lý


def system_of(url: str) -> str:
    """Hai công ty cùng hệ thống không mở cùng lúc, để site không thấy nhiều lượt vào dồn dập."""
    adapter = find_adapter(url)
    return adapter.name if adapter is not GENERIC else urlsplit(url).hostname or ""


@dataclass(eq=False)
class _Lane:
    """Một công ty đang mở."""

    session: CompanySession
    account: Account
    reader: MailReader | None = None
    on_top: Callable[[Page], None] | None = None
    message: str = ""
    started: float = field(default_factory=time.monotonic)
    message_since: float = field(default_factory=time.monotonic)


@dataclass
class _Asked:
    job: Job
    account: Account
    title: str
    label: str
    mark: str
    reading: Reading
    opened: list[str]  # tên các thư app đã mở, đã lọc
    prompt: Prompt


def _too_long(asked: _Asked) -> set[str]:
    """Thư chưa gửi trọn thì lần sau đọc lại, khi đó ít thư hơn nên vừa.

    Thư nào cũng bị cắt thì vẫn tính là xong thư mới nhất, để không đọc mãi một chỗ.
    """
    cut = [mail.key for mail in asked.reading.opened if mail.key in asked.prompt.cut]
    return set(cut[1:] if len(cut) == len(asked.reading.opened) else cut)


class Updater(QObject):
    changed = Signal()  # tiến độ
    account_updated = Signal(int)
    finished = Signal()

    def __init__(self, store: Store, open_session, release_session, parent: QObject):
        """open_session(id) trả về (session, "") hoặc (None, lý do không mở được)."""
        super().__init__(parent)
        self._store = store
        self._open, self._release = open_session, release_session
        self.running = False
        self.view = View()  # khối đang chọn lúc bắt đầu, giữ nguyên cho cả lượt
        self.outcomes: list[Outcome] = []
        self._queue: list[int] = []
        self._total = 0
        self._lanes: list[_Lane] = []
        self._asked: dict[int, _Asked] = {}
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(AI_AT_ONCE)
        self._timer = QTimer(self, interval=500)
        self._timer.timeout.connect(self._tick)

    @property
    def total(self) -> int:
        return self._total

    def status(self) -> str:
        if self._lanes:
            names = ", ".join(lane.account.name for lane in self._lanes)
            count = f"{self._total - len(self._queue)}/{self._total}"
            only = self._lanes[0].reader if len(self._lanes) == 1 else None
            step = f", {only.status}" if only else ""
            return f"Đang mở {names} ({count}){step}"
        return f"Đang chờ AI tóm tắt {len(self._asked)} công ty"

    def states(self) -> dict[int, str]:
        """Từng công ty của lượt này đang tới đâu, chỉ để hiện cho người dùng."""
        states = dict.fromkeys(self._queue, "waiting")
        for lane in self._lanes:
            states[lane.account.id] = "reading" if lane.reader else "opening"
        states.update(dict.fromkeys(self._asked, "asking"))
        for outcome in self.outcomes:
            states[outcome.account_id] = "attention" if outcome.attention else "done"
        return states

    def start(self, track: str | None = None, only: int = 0) -> None:
        """track: khối cần tóm tắt, None là khối đang chọn. only: chỉ một công ty, 0 là tất cả."""
        if self.running:
            return
        self.outcomes = []
        view = View.load(self._store)
        self.view = view if track is None else View(track, view.hidden)
        self._queue = [
            a.id
            for a in self._store.accounts()
            if a.url and not a.registering and only in (0, a.id)
        ]
        self._total = len(self._queue)
        self.running = True
        self._next()

    def stop(self) -> None:
        self._queue.clear()
        for asked in self._asked.values():
            asked.job.runner.cancel()
        for lane in list(self._lanes):
            self._leave(lane)

    def shutdown(self) -> None:
        self.stop()
        self._pool.waitForDone(5000)

    # --- từng công ty ---
    def _find(self, account_id: int) -> Account | None:
        """None nếu công ty đã bị xóa trong lúc cập nhật."""
        return next((a for a in self._store.accounts() if a.id == account_id), None)

    def _add(self, account: Account, text: str, attention: bool = False) -> None:
        self.outcomes.append(Outcome(account.id, account.name, text, attention))

    def _pick(self) -> Account | None:
        """Công ty tiếp theo mở được ngay: không cùng hệ thống với công ty đang mở."""
        busy = {system_of(lane.account.url) for lane in self._lanes}
        for account_id in list(self._queue):
            account = self._find(account_id)
            if account is None:
                self._queue.remove(account_id)
            elif system_of(account.url) not in busy:
                self._queue.remove(account_id)
                return account
        return None

    def _next(self) -> None:
        while len(self._lanes) < AT_ONCE and (account := self._pick()):
            if account.login_fails >= MAX_FAILS:
                self._add(account, "Đăng nhập đã thất bại, cần kiểm tra ID và mật khẩu.", True)
                continue
            session, problem = self._open(account.id)
            if session is None:
                self._add(account, problem, True)
                continue
            lane = _Lane(session, account)
            lane.on_top = lambda page, lane=lane: self._on_top_page(lane, page)
            session.top_page.connect(lane.on_top)
            self._lanes.append(lane)
            self._timer.start()
            # Mở trang chặn luồng vẽ, nên trang thứ hai chờ một nhịp
            QTimer.singleShot(BREATH_MS, self, self._next)
            break
        self.changed.emit()
        self._finish_if_idle()

    def _leave(self, lane: _Lane) -> None:
        self._lanes.remove(lane)
        if not self._lanes:
            self._timer.stop()
        session, reader = lane.session, lane.reader
        if reader:
            reader.cancel()
            reader.deleteLater()
        else:
            session.top_page.disconnect(lane.on_top)
        if not session.closed:
            self._release(session)
            if reader and reader.moved and not session.closed:
                session.go_home()  # người dùng đang xem công ty này, trả về trang đầu
        # Đang ở trong signal của session vừa đóng, nên chờ một nhịp rồi mới mở công ty tiếp.
        # Đóng trang cũ và mở trang mới đều chặn luồng vẽ, tách ra thì đỡ khựng
        QTimer.singleShot(BREATH_MS if self._queue else 0, self, self._next)

    def _tick(self) -> None:
        for lane in list(self._lanes):
            if problem := self._problem(lane):
                self._add(lane.account, problem, True)
                self._leave(lane)

    def _problem(self, lane: _Lane) -> str:
        """Lý do phải bỏ công ty này, trống là chờ tiếp."""
        moment, message = time.monotonic(), lane.session.last_message
        if message != lane.message:
            lane.message, lane.message_since = message, moment
        if lane.session.closed:
            return "Bị đóng giữa chừng."
        if lane.reader:
            return ""  # có giới hạn thời gian riêng
        waiting_user = message and message != LOGGING_IN
        if waiting_user and moment - lane.message_since >= STUCK_AFTER:
            return message
        if moment - lane.started >= COMPANY_TIMEOUT:
            code, seconds = Code.MYPAGE_NOT_REACHED, moment - lane.started
            diagnostics.failed(lane.session.system, Step.OPEN_PAGE, code, seconds=seconds)
            return f"Chưa vào được mypage sau {COMPANY_TIMEOUT} giây."
        return ""

    def _on_top_page(self, lane: _Lane, page: Page) -> None:
        lane.session.top_page.disconnect(lane.on_top)
        account = lane.account
        reader = MailReader(lane.session, self._store.known_mails(account.id), self)
        lane.reader = reader
        reader.progress.connect(self.changed)
        reader.finished.connect(lambda reading: self._on_read(lane, page, reading))
        reader.outline.connect(lambda name, html: self._keep_outline(account, name, html))
        reader.start(page)
        self.changed.emit()

    def _keep_outline(self, account: Account, name: str, html: str) -> None:
        if (secrets := hidden_words(self._store, account)) is not None:
            scan.save(account.id, name, html, secrets)

    def _on_read(self, lane: _Lane, page: Page, reading: Reading) -> None:
        account, mark = lane.account, summary_mark(page.text)
        if reading.opened or self._store.summarized_mark(account.id) != mark:
            self._ask(account, page, mark, reading)
        else:
            self._store.mark_mails(account.id, reading.done)
            self._add(account, " ".join([NOTHING_NEW, *reading.notes]))
        self._leave(lane)

    # --- AI ---
    def _ask(self, account: Account, page: Page, mark: str, reading: Reading) -> None:
        secrets = hidden_words(self._store, account)
        if secrets is None:
            self._add(account, "Không đọc được Credential Manager nên không gửi cho AI.", True)
            return
        provider = chosen_provider(self._store)
        pages = [replace(page, kind="trang_dau"), *reading.pages]
        known = already_told(self._store, account.id)
        prompt = build_summary(account.name, pages, secrets, known)
        runner, system = make_runner(self._store), diagnostics.System.of(account.url)
        job = Job(account.id, provider, prompt, runner, read_summary, system)
        job.signals.done.connect(self._on_done)
        job.signals.failed.connect(self._on_failed)
        title = page.title or "(không tên)"
        opened = [redact(mail.title(), secrets) for mail in reading.opened]
        self._asked[account.id] = _Asked(
            job, account, title, provider.label, mark, reading, opened, prompt
        )
        self._pool.start(job)

    def _on_done(self, account_id: int, raw: str) -> None:
        asked = self._asked.pop(account_id)
        if self._find(account_id):
            added = save_summary(
                self._store,
                account_id,
                asked.title,
                asked.label,
                raw,
                asked.prompt.pages,
                asked.mark,
                asked.opened,
            )
            later = _too_long(asked)
            if added is not None:  # AI lỗi hoặc không cho ngày thì lần sau đọc lại
                done = [key for key in asked.reading.done if key not in later]
                self._store.mark_mails(account_id, done)
            news = len(self._store.unread_news().get(account_id, []))
            parts = [f"{news} dòng mới"] if news else []
            if asked.reading.opened:
                parts.append(f"{len(asked.reading.opened)} thư mới")
            mine = [event for event in added or () if self.view.in_track(event)]
            if mine:
                parts.append(f"{len(mine)} sự kiện mới")
            if away := len(added or ()) - len(mine):
                parts.append(f"{away} sự kiện mới của khối kia")
            text = ", ".join(parts) or "đã tóm tắt"
            if added is None:
                text += ", nhưng AI không trả về danh sách ngày"
            text = f"{text[0].upper()}{text[1:]}."
            notes = list(asked.reading.notes)
            if later:
                notes.append(f"{len(later)} thư quá dài, lần sau đọc tiếp.")
            self._add(asked.account, " ".join([text, *notes]))
            if added is not None:
                self.account_updated.emit(account_id)
        self.changed.emit()
        self._finish_if_idle()

    def _on_failed(self, account_id: int, error: str) -> None:
        self._add(self._asked.pop(account_id).account, f"Chưa tóm tắt được: {error}", True)
        self.changed.emit()
        self._finish_if_idle()

    def _finish_if_idle(self) -> None:
        if self.running and not (self._lanes or self._queue or self._asked):
            self.running = False
            self.finished.emit()
