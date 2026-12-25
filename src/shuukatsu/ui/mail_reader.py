"""Đọc hộp thư trong phiên của một công ty: mở danh sách, mở từng thư chưa đọc, lấy chữ.

Chạy sau khi đã vào mypage. Trang nào không như mong đợi thì dừng và trả về phần đã đọc được.
"""

import json
import time

from PySide6.QtCore import QObject, QTimer, QUrl, Signal

from .. import autologin, diagnostics, mailbox, scan
from ..ai import Page
from ..diagnostics import Code, Step
from ..mailbox import Mail, Reading
from .browser import WORLD, CompanySession

POLL_MS = 400
PAGE_TIMEOUT = 12  # giây chờ một trang mở ra
TOTAL_TIMEOUT = 150  # giây cho cả hộp thư của một công ty


def _address(page: Page) -> str:
    return page.url.partition("#")[0]


class MailReader(QObject):
    progress = Signal()
    finished = Signal(object)  # Reading
    outline = Signal(str, str)  # tên trang, khung HTML của trang

    def __init__(self, session: CompanySession, known: set[str], parent: QObject):
        super().__init__(parent)
        self.session = session
        self.moved = False  # đã rời trang đầu
        self.status = "tìm hộp thư"
        self._known = known
        self._result = Reading()
        self._queue: list[Mail] = []
        self._rest: list[Mail] = []
        self._failed = 0
        self._ways: list[str] = []  # các cách quay về danh sách chưa thử, cho thư đang mở
        self._top_ways = ["page", "history"]  # cách đã quay về được thì đứng đầu
        self._way = ""
        self._saw_all = False  # đã theo link "xem tất cả thư"
        self._at_top = False  # danh sách thư nằm ngay trên trang đầu
        self._over = False
        self._timer = QTimer(self, interval=POLL_MS)
        self._timer.timeout.connect(self._poll)

    def start(self, top: Page) -> None:
        self._begun = time.monotonic()
        self._deadline = self._begun + TOTAL_TIMEOUT
        self._here = top
        self.session.set_reading(True)
        self._draw("top")
        self._run("box", self._on_box)

    def cancel(self) -> None:
        self._over = True
        self._timer.stop()
        if not self.session.closed:
            self._drop_popups()
            self.session.set_reading(False)

    def _finish(self, *notes: str, problem: Code | None = None) -> None:
        if self._over:
            return
        system, seconds = self.session.system, time.monotonic() - self._begun
        if problem:
            diagnostics.failed(system, Step.READ_MAIL, problem, seconds=seconds)
        else:
            diagnostics.succeeded(system, Step.READ_MAIL, seconds)
        self._result.notes += notes
        self.cancel()
        self.finished.emit(self._result)

    # --- chạy script và chờ trang ---
    def _draw(self, name: str, then=None) -> None:
        def done(html: object) -> None:
            if not self._over and html:
                self.outline.emit(name, str(html))
            if then and not self._over:
                then()

        self.session.view.page().runJavaScript(scan.script(), WORLD, done)

    def _run(self, action: str, then, **fields: object) -> None:
        def done(raw: object) -> None:
            if not self._over and not self.session.closed:
                then(autologin.parse_result(raw))

        page = self.session.view.page()
        page.runJavaScript(mailbox.script(action, **fields), WORLD, done)

    def _wait_page(self, then) -> None:
        """Gọi then(trang) khi một trang khác đã hiện và đứng yên, then(None) nếu chờ quá lâu."""
        self.moved = True
        self._then, self._last, self._asking = then, None, False
        self._until = time.monotonic() + PAGE_TIMEOUT
        self._timer.start()

    def _poll(self) -> None:
        if self.session.closed:
            self.cancel()
            return
        if self.session.last_message:  # đòi đăng nhập lại, mất mạng, trang sập
            self._timer.stop()
            text = "Chưa đọc hết hộp thư vì trang bị gián đoạn."
            self._finish(text, problem=Code.MAIL_INTERRUPTED)
            return
        if time.monotonic() > self._until:
            self._timer.stop()
            self._then(None)
            return
        popups = self.session.popups()
        view = popups[-1] if popups else self.session.view
        if view.page().isLoading() or self._asking:
            return
        self._asking = True
        self.session.read(view, self._on_text)

    def _on_text(self, page: Page) -> None:
        self._asking = False
        if self._over or not self._timer.isActive():
            return
        seen = (page.url, page.text)
        steady = seen == self._last
        self._last = seen
        # Chỉ khác phần sau dấu # thì vẫn là trang cũ, vừa cuộn tới một chỗ khác
        moved = (_address(page), page.text) != (_address(self._here), self._here.text)
        if steady and page.text.strip() and moved:
            self._timer.stop()
            self._then(page)

    def _drop_popups(self) -> bool:
        return self.session.drop_popups() > 0

    # --- danh sách thư ---
    def _on_box(self, box: dict | None) -> None:
        if box is None:
            self._look_here("Không tìm thấy hộp thư.", Code.MAILBOX_NOT_FOUND)
            return
        self._saw_all = box["all"]
        self._open_link(box, self._on_list_page)

    def _open_link(self, link: dict, then) -> None:
        if link["url"]:
            self._load(link["url"], then)
        else:
            self._click("open_box", then, label=link["label"])

    def _look_here(self, note: str, problem: Code) -> None:
        """Không vào được hộp thư: vài mypage hiện thư ngay trên trang đầu."""

        def done(found: dict | None) -> None:
            mails = mailbox.read_list(found["mails"]) if found else []
            if mails:
                self._at_top, self._listing = True, self._here
                self._begin(mails)
            else:
                self._finish(note, problem=problem)

        self._run("mails", done, strict=True)

    def _load(self, url: str, then) -> None:
        self.session.view.load(QUrl(url))
        self._wait_page(then)

    def _click(self, action: str, then, **fields: object) -> None:
        def done(result: dict | None) -> None:
            # Không có kết quả là trang đã chuyển đi ngay khi bấm
            if result is None or result["clicked"]:
                self._wait_page(then)
            else:
                then(None)

        self._run(action, done, **fields)

    def _on_list_page(self, page: Page | None) -> None:
        if page is None:
            self._look_here("Không mở được hộp thư.", Code.MAILBOX_NOT_OPENED)
            return
        if self._drop_popups():  # hộp thư ở cửa sổ con: đưa về khung chính để đọc tiếp
            self._load(page.url, self._on_list_page)
            return
        self._listing = self._here = page
        self._draw("mails")
        self._run("mails", self._on_mails, strict=False)

    def _on_mails(self, found: dict | None) -> None:
        if found and found["all"] and not self._saw_all:
            # Trang này mới hiện vài thư. Link kia không mở được thì dùng luôn trang này
            self._saw_all = True
            self._open_link(
                found["all"],
                lambda page: self._on_list_page(page) if page else self._on_mails(found),
            )
            return
        mails = mailbox.read_list(found["mails"]) if found else []
        listing = Page("Danh sách thư", self._listing.url, self._listing.text, "danh_sach_thu")
        self._result.pages.append(listing)
        if not mails:
            empty = found and found["empty"]
            if empty:
                self._finish()
            else:
                text = "Không nhận ra danh sách thư trong hộp thư."
                self._finish(text, problem=Code.MAIL_LIST_NOT_FOUND)
            return
        self._begin(mails)

    def _begin(self, mails: list[Mail]) -> None:
        self._queue, self._rest = mailbox.choose(mails, self._known)
        self._total = len(self._queue)
        self._next()

    # --- từng thư ---
    def _next(self) -> None:
        if not self._queue:
            self._wrap_up()
            return
        if time.monotonic() > self._deadline:
            self._wrap_up()
            return
        mail = self._queue[0]
        self.status = f"đọc thư {self._total - len(self._queue) + 1}/{self._total}"
        self.progress.emit()
        self._ways = list(self._top_ways) if self._at_top else ["box"]
        if mail.url:
            self._load(mail.url, self._on_mail)
        else:
            self._press(mail)

    def _press(self, mail: Mail) -> None:
        def done(result: dict | None) -> None:
            if result is None or result["clicked"]:
                if self._way in self._top_ways:
                    self._top_ways.sort(key=lambda way: way != self._way)
                self._wait_page(self._on_mail)
            elif self._ways:  # đang đứng ở thư vừa đọc, quay lại danh sách rồi tìm lại
                way = self._way = self._ways.pop(0)
                if way == "box":
                    self._run("box", self._go_back)
                elif way == "page":
                    self._reopen_top()
                else:
                    self._history_back()
            elif self._at_top:  # không về được danh sách thì các thư sau cũng vậy
                self._failed += 1
                self._queue.pop(0)
                self._draw("lost", self._wrap_up)
            else:
                self._on_mail(None)

        self._run(
            "open_mail",
            done,
            label=mail.label,
            date=mail.date,
            nth=mail.nth,
            strict=self._at_top,
        )

    def _go_back(self, box: dict | None) -> None:
        """Ưu tiên link hộp thư trên trang thư: lùi trang hay hỏng khi danh sách là kết quả POST."""
        if box:
            self._open_link(box, self._on_back)
        else:
            self._history_back()

    def _reopen_top(self) -> None:
        """Mở lại trang đầu từ chính trang đang đứng, như khi bấm link ホーム.

        SNAR có vẻ không nhận khi địa chỉ được mở thẳng, không phải từ một trang của site.
        """
        script = f"location.assign({json.dumps(self._listing.url)})"
        self.session.view.page().runJavaScript(script, WORLD)
        self._wait_page(self._on_back)

    def _history_back(self) -> None:
        history = self.session.view.page().history()
        items = [i for i in history.backItems(10) if i.url().toString() == self._listing.url]
        if items:  # danh sách là kết quả POST thì trình duyệt báo lỗi tải, và việc đọc dừng ở đây
            history.goToItem(items[-1])
            self._wait_page(self._on_back)
        else:
            self._on_back(None)

    def _on_back(self, page: Page | None) -> None:
        if page is None and not self._at_top:
            self._on_mail(None)
            return
        self._here = page or self._here
        self._press(self._queue[0])

    def _on_mail(self, page: Page | None) -> None:
        mail = self._queue.pop(0)
        if page is None:
            self._failed += 1
        else:
            self._result.pages.append(mailbox.mail_page(mail, page, self._listing))
            self._result.opened.append(mail)
            self._result.done.append(mail.key)
            if not self._drop_popups():
                self._here = page
                if self._at_top and len(self._result.opened) == 1:
                    self._draw("mail")
        self._next()

    def _wrap_up(self) -> None:
        notes = []
        if failed := self._failed + len(self._queue):
            notes.append(f"{failed} thư chưa mở được.")
        blocked = [m for m in self._rest if m.blocked]
        if blocked:
            notes.append(f"{len(blocked)} thư bạn tự mở: {blocked[0].label[:40]}.")
        older = [m for m in self._rest if not m.blocked]
        # Lần đầu thì hộp thư toàn thư cũ: chỉ đọc các thư mới nhất, phần sau coi như đã biết
        if older and not self._known:
            notes.append(f"Bỏ qua {len(older)} thư cũ hơn.")
            self._result.done += [m.key for m in older]
        elif older:
            notes.append(f"Còn {len(older)} thư, lần sau đọc tiếp.")
        self._result.done += [m.key for m in blocked]
        self._finish(*notes, problem=Code.MAIL_NOT_OPENED if failed else None)
