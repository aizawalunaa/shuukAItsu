"""Một lệnh "AI làm trên trang": đọc trang, hỏi AI, làm từng việc, lặp lại tới khi xong.

Chỉ chạy trên mypage đang hiện trước mặt người dùng. Gặp trang đăng nhập, mã xác minh, CAPTCHA hay ô
mật khẩu thì dừng, để người dùng tự xử lý.
"""

import itertools
import secrets as random
import time
from dataclasses import dataclass

from PySide6.QtCore import QObject, QThreadPool, QTimer, Signal

from .. import agent, autofill, autologin
from ..adapters import find_adapter
from ..i18n import t, translate
from ..prompt import build_action
from ..redact import redact
from ..store import Account, Store
from .ai_job import Job, chosen_provider, make_runner
from .browser import WORLD, CompanySession

POLL_MS = 200
CALM = 1.2  # giây trang phải đứng yên, vì nhiều trang dựng thêm bằng JavaScript
PAGE_TIMEOUT = 30  # trang không báo tải xong thì vẫn đọc phần đã có
SCRIPT_TIMEOUT = 10
TRIES = 3  # số lần liên tiếp trang đổi giữa chừng, hoặc AI trả lời sai mẫu

WHY = {  # agent.js trả về -> câu hiện cho người dùng
    "action": "Nút này có thể gửi, đặt lịch hoặc thay đổi gì đó.",
    "unsure": "App không chắc nút này làm gì.",
    "outside": "Link này mở một trang khác. AI sẽ dừng ở đó.",
    "agree": "Tick ô này là đồng ý với điều khoản.",
    "overwrite": "Ô này đang có chữ, điền vào sẽ mất chữ cũ.",
}
BAD = {  # chỉ để AI đọc, không hiện ra
    "off": "phần tử đang khóa",
    "kind": "phần tử này không dùng được theo cách đó",
    "long": "dài hơn giới hạn của ô",
    "format": "ô không nhận chữ dạng này",
    "option": "không có lựa chọn nào khớp",
}
_ids = itertools.count(1)


@dataclass
class Permit:
    """Một việc đang chờ người dùng đồng ý. Đồng ý chỉ có giá trị cho đúng việc này."""

    id: int
    title: str
    why: str
    step: agent.Step


class PageAgent(QObject):
    stepped = Signal(str)  # một việc vừa làm
    changed = Signal()  # bắt đầu chờ, hoặc hết chờ người dùng
    finished = Signal(str, str)  # ai hoặc note, và câu cuối cùng

    def __init__(
        self,
        store: Store,
        session: CompanySession,
        account: Account,
        task: str,
        history: list[tuple[str, str]],
        secrets: list[str],
        parent: QObject,
    ):
        super().__init__(parent)
        self.session = session
        self.permit: Permit | None = None
        self._store, self._account, self._task = store, account, task
        self._history, self._secrets = history, secrets
        self._log: list[str] = []  # AI đọc để biết đã làm gì
        self._steps: list[agent.Step] = []
        self._turns = self._missed = self._wrong = 0
        self._over = False
        self._call = 0  # số của lần gọi script gần nhất, để bỏ kết quả tới muộn
        self._token = self._url = ""
        self._view = session.view
        self._job: Job | None = None
        self._runner = None
        self._timer = QTimer(self, interval=POLL_MS)
        self._timer.timeout.connect(self._poll)

    def start(self) -> None:
        self._wait()

    def stop(self, text: str = "") -> None:
        self._finish("note", text or t("Đã dừng."))

    def _finish(self, role: str, text: str) -> None:
        if self._over:
            return
        self._over = True
        self._timer.stop()
        self.permit = None
        if self._runner:
            self._runner.cancel()
        self.finished.emit(role, text)
        if self._job is None:
            self.deleteLater()  # luồng phụ còn chạy thì chờ nó xong, ở _job_over

    # --- chờ trang đứng yên ---
    def _wait(self) -> None:
        self._waiting = True
        self._since = time.monotonic()
        self._deadline = self._since + PAGE_TIMEOUT
        self._timer.start()

    def _poll(self) -> None:
        now = time.monotonic()
        if self.session.closed:
            self._finish("note", t("Trang đã đóng nên AI dừng."))
        elif not self._waiting:  # đang chờ script trả lời
            if now > self._deadline:
                self._again()
        elif self.session.asking:  # hộp thoại của trang đang chờ người dùng trả lời
            self._since, self._deadline = now, now + PAGE_TIMEOUT
        elif not self.session.at_rest() and now < self._deadline:
            self._since = now
        elif now - self._since >= CALM:
            self._timer.stop()
            self._look()

    def _run(self, script: str, then) -> None:
        self._call += 1
        call = self._call
        self._waiting = False
        self._deadline = time.monotonic() + SCRIPT_TIMEOUT
        self._timer.start()

        def done(raw: object) -> None:
            if self._over or call != self._call or self.session.closed:
                return
            self._timer.stop()
            result = autologin.parse_result(raw)
            if result is None:  # trang vừa chuyển đi
                self._again()
            else:
                then(result)

        self._view.page().runJavaScript(script, WORLD, done)

    def _again(self) -> None:
        self._call += 1
        self._missed += 1
        if self._missed >= TRIES:
            self._finish("note", t("Trang thay đổi liên tục nên AI không làm tiếp được."))
        else:
            self._wait()

    # --- đọc trang ---
    def _look(self) -> None:
        self._view = self.session.front_view()
        self._url = self._view.url().toString()
        if not autofill.trusted(self._url, self.session.home_url):
            text = t("Trang đang mở không thuộc mypage của công ty nên AI không thao tác ở đây.")
            self._finish("note", text)
            return
        self._run(autologin.probe_script(find_adapter(self._url)), self._on_probe)

    def _on_probe(self, probe: dict) -> None:
        if probe.get("state") != "other" or probe.get("passwords") or probe.get("captcha"):
            self._finish(
                "note",
                t(
                    "Trang này cần đăng nhập, mật khẩu hoặc mã xác minh. Bạn tự làm bước này, "
                    "rồi bảo AI làm tiếp."
                ),
            )
            return
        self._token = random.token_hex(8)
        self._run(agent.script("look", token=self._token), self._ask_ai)

    # --- hỏi AI ---
    def _ask_ai(self, page: dict) -> None:
        if self._turns >= agent.MAX_TURNS:
            self._finish("note", t("AI đã làm nhiều bước mà chưa xong nên app dừng lại."))
            return
        self._turns += 1
        prompt = build_action(
            self._account.name, self._task, page, self._url, self._log, self._secrets, self._history
        )
        self._runner = make_runner(self._store)
        self._job = Job(self._account.id, chosen_provider(self._store), prompt, self._runner)
        self._job.signals.done.connect(self._on_reply)
        self._job.signals.failed.connect(self._on_failed)
        QThreadPool.globalInstance().start(self._job)

    def _job_over(self) -> None:
        self._job = self._runner = None
        if self._over:
            self.deleteLater()

    def _on_failed(self, _account_id: int, text: str) -> None:
        self._job_over()
        self._finish("note", translate(text))

    def _on_reply(self, _account_id: int, raw: str) -> None:
        self._job_over()
        if self._over:
            return
        if self.session.closed:
            self._finish("note", t("Trang đã đóng nên AI dừng."))
            return
        reply = agent.read_reply(raw)
        if reply is None:
            self._wrong += 1
            if self._wrong >= TRIES:
                self._finish("note", t("AI trả lời không đúng mẫu nên app không làm gì thêm."))
                return
            self._note("Câu trả lời của bạn không đúng mẫu JSON nên app chưa làm gì.")
            self._wait()
            return
        self._wrong = 0
        if reply.done or reply.ask:
            self._finish("ai", reply.done or reply.ask)
            return
        self._steps = reply.steps
        self._next()

    def _note(self, text: str) -> None:
        self._log.append(redact(text, self._secrets))

    # --- làm từng việc ---
    def _next(self) -> None:
        if not self._steps:
            self._wait()  # đọc lại trang để AI thấy kết quả
            return
        step = self._steps.pop(0)
        if agent.has_hidden(step.text):
            self._note(f"Không điền ô số {step.n}: chữ [đã ẩn] không phải nội dung thật.")
            self._next()
            return
        self._do(step, approved=False)

    def _do(self, step: agent.Step, approved: bool) -> None:
        script = agent.script(
            "act",
            token=self._token,
            n=step.n,
            what=step.what,
            text=step.text,
            approved=approved,
        )
        self._run(script, lambda result: self._on_acted(step, result))

    def _on_acted(self, step: agent.Step, result: dict) -> None:
        if result.get("gone"):  # trang đã đổi từ lúc AI đọc
            self._steps = []
            self._note("Trang đã đổi trước khi app làm việc tiếp theo, đọc lại trang.")
            self._again()
            return
        self._missed = 0
        label = redact(result["label"], self._secrets)
        if why := result.get("need"):
            if step.what == "click":
                title = t("AI muốn bấm 「{label}」", label=label)
            elif step.what == "fill":
                title = t("AI muốn thay chữ trong ô 「{label}」", label=label)
            else:
                title = t("AI muốn chọn 「{label}」", label=label)
            self.permit = Permit(next(_ids), title, t(WHY[why]), step)
            self.changed.emit()
            return
        if bad := result.get("bad"):
            limit = f" ({result['limit']} chữ)" if "limit" in result else ""
            self._note(f"Không làm được với 「{label}」: {BAD[bad]}{limit}.")
            self._steps = []  # các việc sau có thể dựa vào việc này, nhất là nút bấm ở cuối
            self._next()
            return
        if step.what == "click":
            text = t("Đã bấm 「{label}」", label=label)
        elif step.what == "fill":
            text = t("Đã điền ô 「{label}」", label=label)
        elif result.get("chosen") == "bỏ":
            text = t("Đã bỏ chọn 「{label}」", label=label)
        elif chosen := result.get("chosen"):
            chosen = redact(chosen, self._secrets)
            text = t("Đã chọn 「{chosen}」 ở ô 「{label}」", chosen=chosen, label=label)
        else:
            text = t("Đã chọn 「{label}」", label=label)
        self._note(text)
        self.stepped.emit(text)
        self._next()

    def answer(self, permit_id: int, yes: bool) -> None:
        """Người dùng trả lời. Bấm đúp hay trả lời muộn thì số không khớp nữa, bỏ qua."""
        permit = self.permit
        if permit is None or permit.id != permit_id:
            return
        self.permit = None
        self.changed.emit()
        if yes:
            self._do(permit.step, approved=True)
        else:
            self._finish("note", t("Bạn không cho làm việc này nên AI dừng."))
