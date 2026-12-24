"""Dashboard: hạn chót và sự kiện của các công ty, theo khối, nhóm và thời gian."""

from collections import Counter
from datetime import datetime, timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from ..i18n import t
from ..labels import DOUBTS, TOPICS, TRACKS
from ..store import EVENT_KINDS, STAGES, Account, Event, Store
from ..view import View
from . import motion, theme
from .company_list import countdown
from .export import open_google_calendar
from .timeline import Timeline
from .updater import NOTHING_NEW, Updater

WEEKDAYS = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật")
SHORT_DAYS = ("T2", "T3", "T4", "T5", "T6", "T7", "CN")
KEEP_OVERDUE = timedelta(days=14)  # hạn chót cũ hơn thì thôi nhắc
SOON = timedelta(days=7)
STAGE_ORDER = ("offer", "interview", "test", "es", "entry", "", "closed")  # đi xa nhất ở trên
CARD_WIDTH = 400  # bề ngang tối thiểu của một dòng công ty
URGENT = 3  # hạn chót còn từng này ngày trở xuống thì tô cả dòng
DAY_WIDTH, MONTH_WIDTH = 38, 34  # hai cột ngày của bảng
ACTION_WIDTH = 30


def group_events(events: list[Event], now: datetime) -> list[tuple[str, list[Event]]]:
    """Chia theo độ gấp. Sự kiện đã qua thì bỏ, riêng hạn chót đã qua còn nhắc một thời gian."""
    groups: dict[str, list[Event]] = {
        "Đã quá hạn": [],
        "Hôm nay": [],
        "7 ngày tới": [],
        "Sau đó": [],
        "Đã xong": [],
    }
    for event in events:
        when = event.when()
        if event.status == "hidden":
            continue
        if event.status == "done":
            if when >= now - KEEP_OVERDUE:
                groups["Đã xong"].append(event)
        elif when < now:
            if event.kind == "deadline" and when >= now - KEEP_OVERDUE:
                groups["Đã quá hạn"].append(event)
        elif when.date() == now.date():
            groups["Hôm nay"].append(event)
        elif when.date() <= (now + SOON).date():
            groups["7 ngày tới"].append(event)
        else:
            groups["Sau đó"].append(event)
    return [(name, items) for name, items in groups.items() if items]


def group_topics(events: list[Event], now: datetime) -> list[tuple[str, list[Event]]]:
    """Chia theo nhóm intern, senko... Trong mỗi nhóm vẫn xếp theo thời gian, việc xong ở cuối."""
    urgency = dict(group_events(events, now))
    done = urgency.pop("Đã xong", [])
    alive = [event for items in urgency.values() for event in items]
    groups = [(label, [e for e in alive if e.topic == key]) for key, label in TOPICS.items()]
    return [(name, items) for name, items in (*groups, ("Đã xong", done)) if items]


def due_soon(events: list[Event], now: datetime) -> int:
    """Số việc chưa xong từ giờ tới hết 7 ngày nữa."""
    return sum(
        e.status == "open" and now <= e.when() and e.when().date() <= (now + SOON).date()
        for e in events
    )


class _Clickable(QFrame):
    clicked = Signal()

    def __init__(self, name: str, tip: str):
        super().__init__(objectName=name, toolTip=tip)
        self.setAccessibleName(tip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(event)


class EventRow(_Clickable):
    status_changed = Signal(int, str)
    move_answered = Signal(int, bool)
    to_calendar = Signal()
    labels_changed = Signal(int, str, str)  # id, khối, nhóm

    def __init__(self, event: Event, account: Account, now: datetime, old: Event | None = None):
        """old: sự kiện cũ mà sự kiện này có thể là bản dời ngày."""
        super().__init__("eventRow", f"Mở {account.name}")
        when = event.when()
        is_open = event.status == "open"
        days = (when.date() - now.date()).days
        close = is_open and event.kind == "deadline" and when >= now and days <= URGENT
        self.setProperty("urgent", close)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 10, 8, 10)
        layout = QHBoxLayout()
        layout.setSpacing(12)
        outer.addLayout(layout)

        day = QLabel(f"{when.day:02}", objectName="eventDay")
        day.setFixedWidth(DAY_WIDTH)
        about_day = QLabel(f"{SHORT_DAYS[when.weekday()]}\nth.{when.month}", objectName="muted")
        about_day.setFixedWidth(MONTH_WIDTH)
        layout.addWidget(day, 0, Qt.AlignmentFlag.AlignTop)
        layout.addWidget(about_day, 0, Qt.AlignmentFlag.AlignTop)

        middle = QVBoxLayout()
        middle.setSpacing(2)
        title = theme.ElidedLabel(event.title, "eventTitle")
        middle.addWidget(title)
        if event.original and event.original != event.title:
            middle.addWidget(theme.ElidedLabel(event.original, "original"))
        source = QHBoxLayout()
        source.setSpacing(6)
        picture = QLabel()
        picture.setPixmap(theme.avatar(account.name, account.id, 16))
        source.addWidget(picture)
        if event.doubt in DOUBTS:
            unsure = QLabel(t("Chưa chắc"), objectName="tag")
            unsure.setToolTip(t(DOUBTS[event.doubt]))
            source.addWidget(unsure)
        if event.track:
            source.addWidget(QLabel(TRACKS[event.track], objectName="tag"))
        source.addWidget(theme.ElidedLabel(account.name, "original"), 1)
        middle.addLayout(source)
        layout.addLayout(middle, 1)

        right = Qt.AlignmentFlag.AlignRight
        side = QVBoxLayout()
        side.setSpacing(2)
        clock = QLabel(event.time, objectName="clock", alignment=right)
        if not event.time:
            clock.hide()  # đừng gọi setVisible(True): chưa có cha thì nó bật thành cửa sổ riêng
        left = QLabel(countdown(event, now) if is_open else "đã xong", alignment=right)
        kind = QLabel(EVENT_KINDS[event.kind], alignment=right)
        theme.set_tone(kind, event.kind)
        if close:
            theme.set_tone(clock, "deadline")
        side.addWidget(clock)
        side.addWidget(left)
        side.addWidget(kind)
        side.addStretch()
        layout.addLayout(side)

        if is_open:
            done = ("check", "Đánh dấu đã xong", "done")
        else:
            done = ("undo", "Chuyển lại thành chưa xong", "open")
        actions = QGridLayout()
        actions.setSpacing(2)
        actions.setColumnMinimumWidth(0, ACTION_WIDTH)  # dòng không có nút lịch vẫn thẳng cột
        actions.setRowStretch(2, 1)
        if is_open and when >= now:
            tip = "Thêm vào Google Calendar"
            actions.addWidget(theme.tool_button("calendar", tip, self.to_calendar.emit), 0, 0)
        sort = theme.tool_button("tag", "Đổi khối hoặc nhóm", lambda: None, "muted")
        menu = QMenu(sort)  # mục bên trong chỉ tạo khi mở, vì mỗi dòng của bảng có một menu
        menu.aboutToShow.connect(lambda: menu.isEmpty() and self._fill_labels(menu, event))
        sort.setMenu(menu)
        sort.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        actions.addWidget(sort, 1, 0)
        for i, (icon, tip, status) in enumerate((done, ("hide", "Ẩn khỏi dashboard", "hidden"))):
            button = theme.tool_button(
                icon, tip, lambda s=status: self.status_changed.emit(event.id, s), "muted"
            )
            actions.addWidget(button, i, 1)
        layout.addLayout(actions)
        if not is_open or when < now:
            for label in (title, day, clock):
                theme.set_tone(label, "muted")
        if old:
            outer.addLayout(self._ask_moved(event, old))

    def _fill_labels(self, menu: QMenu, event: Event) -> None:
        for key, label in TOPICS.items():
            self._label_action(menu, label, event, event.track, key, key == event.topic)
        menu.addSeparator()
        for key, label in (*TRACKS.items(), ("", "Cả hai khối")):
            self._label_action(menu, label, event, key, event.topic, key == event.track)

    def _label_action(
        self, menu: QMenu, text: str, event: Event, track: str, topic: str, checked: bool
    ) -> None:
        action = menu.addAction(text)
        action.setCheckable(True)
        action.setChecked(checked)
        action.triggered.connect(lambda _=False: self.labels_changed.emit(event.id, track, topic))

    def _ask_moved(self, event: Event, old: Event) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(DAY_WIDTH + MONTH_WIDTH + 24, 4, 8, 0)
        row.setSpacing(6)
        before = f"{old.when():%d/%m} {old.time}".strip()
        row.addWidget(theme.ElidedLabel(f"Dời từ {before} sang ngày này?"), 1)
        for text, tip, moved in (
            ("Đúng", "Ẩn ngày cũ", True),
            ("Không", "Đây là hai việc khác nhau, giữ cả hai", False),
        ):
            button = QPushButton(text, objectName="chip", toolTip=tip)
            button.clicked.connect(
                lambda _=False, moved=moved: self.move_answered.emit(event.id, moved)
            )
            row.addWidget(button)
        return row


class StageButton(QPushButton):
    """Bước tuyển chọn. Có gợi ý của AI thì hiện kèm dấu hỏi, chờ người dùng xác nhận."""

    chosen = Signal(int, str)
    rejected = Signal(int)

    def __init__(self, account: Account, stage: str):
        hint = account.stage_hint if account.stage_hint != stage else ""
        super().__init__(f"{STAGES[hint]}?" if hint else STAGES[stage], objectName="stage")
        self.setToolTip("AI gợi ý, bấm để xác nhận" if hint else "Bấm để đổi bước tuyển chọn")
        self.setAccessibleName(f"Bước tuyển chọn của {account.name}: {self.text()}")
        if hint:
            theme.set_tone(self, "selection")
        menu = QMenu(self)
        if hint:
            menu.addAction(theme.icon("check"), f"Đúng, đang ở {STAGES[hint]}").triggered.connect(
                lambda _=False: self.chosen.emit(account.id, hint)
            )
            menu.addAction(theme.icon("close"), "Không phải").triggered.connect(
                lambda _=False: self.rejected.emit(account.id)
            )
            menu.addSeparator()
        for key, label in STAGES.items():
            if not key and stage:
                continue  # đã vào được mypage thì không còn là chưa rõ
            action = menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(key == stage)
            action.triggered.connect(lambda _=False, key=key: self.chosen.emit(account.id, key))
        self.setMenu(menu)


class CompanyFilter(QPushButton):
    """Chọn nhiều công ty. Menu không đóng sau mỗi lần tick."""

    changed = Signal(frozenset)  # các công ty bị bỏ chọn

    def __init__(self):
        super().__init__(objectName="companies", toolTip="Chọn công ty hiện trên dashboard")
        self.boxes: dict[int, QCheckBox] = {}
        self.setMenu(QMenu(self))

    def show_accounts(self, accounts: list[Account], hidden: frozenset[int]) -> None:
        shown = sum(a.id not in hidden for a in accounts)
        self.setText(f"{shown}/{len(accounts)} công ty" if shown < len(accounts) else "Mọi công ty")
        self.setAccessibleName(f"Lọc công ty, đang chọn {self.text()}")
        if [(i, box.text()) for i, box in self.boxes.items()] != [
            (a.id, a.name.replace("&", "&&")) for a in accounts
        ]:
            self._build(accounts)
        for account_id, box in self.boxes.items():
            box.blockSignals(True)
            box.setChecked(account_id not in hidden)
            box.blockSignals(False)

    def _build(self, accounts: list[Account]) -> None:
        menu = self.menu()
        menu.clear()
        self.boxes = {}
        for text, on in (("Chọn tất cả", True), ("Bỏ chọn tất cả", False)):
            button = QPushButton(text, objectName="filter")
            button.clicked.connect(lambda _=False, on=on: self._set_all(on))
            self._add(button)
        menu.addSeparator()
        for account in accounts:
            box = QCheckBox(account.name.replace("&", "&&"))
            box.toggled.connect(lambda _: self._emit())
            self.boxes[account.id] = box
            self._add(box)

    def _add(self, widget: QWidget) -> None:
        action = QWidgetAction(self.menu())
        action.setDefaultWidget(widget)
        self.menu().addAction(action)

    def _set_all(self, on: bool) -> None:
        self.changed.emit(frozenset() if on else frozenset(self.boxes))

    def _emit(self) -> None:
        self.changed.emit(frozenset(i for i, box in self.boxes.items() if not box.isChecked()))


class CompanyCard(_Clickable):
    def __init__(
        self,
        account: Account,
        stage: str,
        status: str,
        upcoming: Event | None,
        summarized: str | None,
        news: int,
    ):
        super().__init__("companyCard", f"Mở {account.name}")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 14, 8)
        layout.setSpacing(10)
        picture = QLabel()
        picture.setPixmap(theme.avatar(account.name, account.id, 30))
        layout.addWidget(picture)
        text = QVBoxLayout()
        text.setSpacing(1)
        text.addWidget(theme.ElidedLabel(account.name))
        if status:
            text.addWidget(theme.ElidedLabel(status, "status"))
        fresh = f"{news} dòng mới. " if news else ""
        if upcoming:
            about = f"{countdown(upcoming)}: {upcoming.title}"
        elif summarized:
            when = datetime.strptime(summarized, "%Y-%m-%d %H:%M")
            about = f"Tóm tắt {when:%d/%m %H:%M}"
        else:
            about = "Chưa tóm tắt" if account.url else "Chưa có URL"
        line = theme.ElidedLabel(fresh + about[0].upper() + about[1:], "muted")
        if news:
            theme.set_tone(line, "accent")
        elif upcoming:
            theme.set_tone(line, upcoming.kind)
        text.addWidget(line)
        layout.addLayout(text, 1)
        self.stage = StageButton(account, stage)
        layout.addWidget(self.stage)


def _sheet() -> tuple[QFrame, QVBoxLayout]:
    """Tờ giấy in có nét mực đậm ở đầu, các dòng bảng nằm bên trong."""
    sheet = QFrame(objectName="sheet")
    rows = QVBoxLayout(sheet)
    rows.setContentsMargins(0, 0, 0, 0)
    rows.setSpacing(0)
    return sheet, rows


def _drop(widget: QWidget) -> None:
    widget.hide()
    widget.deleteLater()


def _group_head(name: str) -> QFrame:
    head = QFrame(objectName="groupHead")
    row = QHBoxLayout(head)
    row.setContentsMargins(16, 5, 16, 5)
    row.addWidget(QLabel(name), 1)
    row.addWidget(QLabel(objectName="figure"))
    return head


class Dashboard(QScrollArea):
    open_account = Signal(int)
    add_event = Signal()
    export = Signal()
    update_all = Signal()
    changed = Signal()
    said = Signal(str, object)  # câu báo, việc cần làm nếu bấm Hoàn tác

    def __init__(self, store: Store, updater: Updater):
        super().__init__(objectName="dashboard", widgetResizable=True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._store = store
        self._updater = updater
        self._view = View.load(store)
        self._topic = ""
        self._heads: dict[str, QFrame] = {}
        self._rows: dict[int, tuple[object, EventRow]] = {}  # nội dung đã vẽ, dòng
        self._companies: dict[int, tuple[object, CompanyCard]] = {}
        self._cards: list[CompanyCard] = []
        self._columns = 0

        body = QWidget(objectName="dashboardBody")
        outer = QVBoxLayout(body)
        outer.setContentsMargins(24, 20, 24, 28)
        outer.setSpacing(6)
        self.headline = QLabel(objectName="headline")
        self.year = QLabel(objectName="year")
        self.summary = QLabel(objectName="muted", wordWrap=True)
        self.update_button = QPushButton(objectName="primary")
        self.update_button.clicked.connect(lambda _=False: self._update_clicked())
        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(self.headline, 0, Qt.AlignmentFlag.AlignBaseline)
        top.addWidget(self.year, 0, Qt.AlignmentFlag.AlignBaseline)
        top.addStretch()
        top.addWidget(self.update_button)
        outer.addLayout(top)
        outer.addWidget(self.summary)
        outer.addSpacing(6)
        outer.addLayout(self._view_bar())
        self._report = QFrame(objectName="report")
        self._report_rows = QVBoxLayout(self._report)
        self._report_rows.setContentsMargins(10, 8, 8, 10)
        self._report_rows.setSpacing(2)
        self._progress_text = theme.ElidedLabel()
        self._progress = QProgressBar(textVisible=False)
        self._progress.setFixedHeight(3)
        self._report_rows.addWidget(self._progress_text)
        self._report_rows.addWidget(self._progress)
        outer.addSpacing(6)
        outer.addWidget(self._report)
        outer.addSpacing(6)

        self.timeline = Timeline()
        self.timeline.open_account.connect(self.open_account)
        chart = QFrame(objectName="sheet")
        inside = QVBoxLayout(chart)
        inside.setContentsMargins(16, 0, 16, 4)
        inside.addWidget(self.timeline)
        outer.addWidget(chart)
        outer.addSpacing(16)

        tools = QHBoxLayout()
        tools.setSpacing(0)
        group = QButtonGroup(self)
        self.topics: dict[str, QPushButton] = {}
        for key, label in (("", "Tất cả"), *TOPICS.items()):
            chip = QPushButton(label, objectName="filter", checkable=True, checked=not key)
            chip.clicked.connect(lambda _=False, key=key: self._set_topic(key))
            group.addButton(chip)
            tools.addWidget(chip)
            self.topics[key] = chip
        tools.addStretch()
        tools.addWidget(theme.tool_button("add", "Thêm sự kiện", self.add_event.emit))
        tools.addWidget(
            theme.tool_button(
                "calendar",
                "Xuất các việc theo khối và công ty đang chọn ra file lịch (.ics)",
                self.export.emit,
            )
        )
        outer.addLayout(tools)

        self._table, self._table_rows = _sheet()
        self._nothing = QLabel(objectName="muted", wordWrap=True)
        self._nothing.setContentsMargins(0, 10, 0, 0)
        outer.addWidget(self._table)
        outer.addWidget(self._nothing)
        outer.addSpacing(20)
        outer.addWidget(QLabel("Công ty", objectName="section"))
        self._reached = QLabel(objectName="muted", wordWrap=True)
        outer.addWidget(self._reached)
        self._company_sheet, rows = _sheet()
        self._grid = QGridLayout()
        self._grid.setSpacing(0)
        rows.addLayout(self._grid)
        outer.addWidget(self._company_sheet)
        outer.addStretch()
        self.setWidget(body)
        motion.SmoothScroll(self)
        self.verticalScrollBar().valueChanged.connect(lambda _v: self.timeline.leave_mark())
        self.refresh()

    def _view_bar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        bar.setSpacing(0)
        group = QButtonGroup(self)
        self.tracks: dict[str, QPushButton] = {}
        for key, label in (*TRACKS.items(), ("", "Cả hai")):
            button = QPushButton(label, objectName="track", checkable=True)
            button.clicked.connect(
                lambda _=False, key=key: self._set_view(View(key, self._view.hidden))
            )
            group.addButton(button)
            bar.addWidget(button)
            self.tracks[key] = button
        self.companies = CompanyFilter()
        self.companies.changed.connect(
            lambda hidden: self._set_view(View(self._view.track, hidden))
        )
        bar.addSpacing(10)
        bar.addWidget(self.companies)
        bar.addStretch()
        return bar

    def _set_view(self, view: View) -> None:
        view.save(self._store)
        self.refresh()
        self.changed.emit()

    def _set_topic(self, topic: str) -> None:
        self._topic = topic
        self.refresh()

    def _update_clicked(self) -> None:
        if self._updater.running:
            self._updater.stop()
        else:
            self.update_all.emit()

    def show_progress(self) -> None:
        """Tiến độ và kết quả của Cập nhật tất cả. Chỉ nêu công ty có gì đó để xem."""
        updater = self._updater
        track = TRACKS.get(self._view.track, "tất cả")
        self.update_button.setText("Dừng" if updater.running else f"Cập nhật {track}")
        self._report.setVisible(updater.running or bool(updater.outcomes))
        self._progress.setVisible(updater.running)
        if updater.running:  # chỉ đổi chữ và vạch, để bảng bên dưới không bị đẩy lên xuống
            if self._progress_text.isHidden():
                self._clear_report()
            waiting = sum(o.attention for o in updater.outcomes)
            note = f". {waiting} công ty cần bạn xem" if waiting else ""
            self._progress_text.setText(updater.status() + note)
            self._progress_text.show()
            self._progress.setMaximum(max(1, updater.total))
            self._progress.setValue(len(updater.outcomes))
            return
        self._progress_text.hide()
        self._clear_report()
        worth = [o for o in updater.outcomes if o.attention or o.text != NOTHING_NEW]
        if updater.outcomes:
            quiet = len(updater.outcomes) - len(worth)
            text = f"Đã cập nhật {len(updater.outcomes)} công ty"
            if updater.view.track:
                text += f" cho {TRACKS[updater.view.track]}"
            text += f", {quiet} công ty không có gì mới." if quiet else "."
            head = QHBoxLayout()
            head.addWidget(theme.ElidedLabel(text), 1)
            head.addWidget(theme.tool_button("close", "Đóng kết quả", self._close_report))
            self._report_rows.addLayout(head)
        for outcome in sorted(worth, key=lambda o: not o.attention):
            row = _Clickable("reportRow", f"Mở {outcome.company}")
            row.clicked.connect(lambda i=outcome.account_id: self.open_account.emit(i))
            line = QHBoxLayout(row)
            line.setContentsMargins(6, 4, 6, 4)
            name = QLabel(outcome.company)
            name.setTextFormat(Qt.TextFormat.PlainText)
            detail = theme.ElidedLabel(outcome.text, "muted")
            if outcome.attention:
                theme.set_tone(detail, "deadline")
            line.addWidget(name)
            line.addWidget(detail, 1)
            self._report_rows.addWidget(row)

    def _clear_report(self) -> None:
        """Bỏ các dòng kết quả, giữ lại hai mảnh báo tiến độ ở đầu."""
        while self._report_rows.count() > 2:
            item = self._report_rows.takeAt(2)
            if item.layout():
                theme.clear_layout(item.layout())
                item.layout().deleteLater()
            else:
                item.widget().hide()
                item.widget().deleteLater()

    def _close_report(self) -> None:
        self._updater.outcomes = []
        self._report.hide()

    def _hidden_text(self, events: list[Event], now: datetime) -> str:
        """Nhắc còn việc nằm ngoài bộ lọc, để không sót hạn chót vì quên đang lọc."""
        ahead = [e for e in events if e.status == "open" and e.when() >= now]
        track = sum(not self._view.in_track(e) for e in ahead)
        company = sum(self._view.in_track(e) and not self._view.shows(e) for e in ahead)
        parts = []
        if track:
            other = TRACKS["ri" if self._view.track == "bun" else "bun"]
            parts.append(f"{track} việc của {other}")
        if company:
            parts.append(f"{company} việc của công ty bỏ chọn")
        return f" Đang ẩn {' và '.join(parts)}." if parts else ""

    def refresh(self) -> None:
        self._view = view = View.load(self._store)
        self.show_progress()
        now = datetime.now()
        accounts = {a.id: a for a in self._store.accounts()}
        everything = self._store.events()
        events = [e for e in everything if view.shows(e)]
        self.tracks[view.track].setChecked(True)
        self.companies.show_accounts(list(accounts.values()), view.hidden)
        self.headline.setText(f"{WEEKDAYS[now.weekday()]}, {now.day} tháng {now.month}")
        self.year.setText(str(now.year))
        soon = due_soon(events, now)
        self.summary.setText(
            (f"{soon} việc trong 7 ngày tới." if soon else "Không có việc nào trong 7 ngày tới.")
            + self._hidden_text(everything, now)
        )
        waiting = Counter(e.topic for e in events if e.status == "open" and e.when() >= now)
        for key, label in TOPICS.items():
            count = f" {waiting[key]}" if waiting[key] else ""
            self.topics[key].setText(label + count)

        by_id = {e.id: e for e in events}
        shown = [e for e in events if not self._topic or e.topic == self._topic]
        groups = (group_events if self._topic else group_topics)(shown, now)
        self.timeline.show_events([(e, accounts[e.account_id]) for e in shown], now)
        body = self.widget()
        body.setUpdatesEnabled(False)  # vẽ một lần khi mọi thứ đã vào chỗ
        try:
            self._show_groups(groups, by_id, accounts, now)
            if everything:
                text = "Không có việc nào khớp với khối, công ty và nhóm đang chọn."
            else:
                text = (
                    "Chưa có sự kiện nào ở đây. Bấm nút Cập nhật, hoặc mở một công ty rồi bấm "
                    "Tóm tắt, app sẽ đưa hạn chót và ngày hẹn trên trang vào dashboard."
                )
            self._nothing.setText(text)
            self._nothing.setVisible(not groups)
            self._show_companies([a for i, a in accounts.items() if i not in view.hidden], events)
        finally:
            body.setUpdatesEnabled(True)

    def _show_groups(self, groups, by_id: dict[int, Event], accounts, now: datetime) -> None:
        """Dòng nào không đổi thì dùng lại, chỉ dựng dòng mới. Dựng lại cả bảng mất cỡ 0,1 giây."""
        wanted: list[QWidget] = []
        heads, rows = {}, {}
        for name, items in groups:
            head = self._heads.get(name) or _group_head(name)
            head.findChild(QLabel, "figure").setText(str(len(items)))
            heads[name] = head
            wanted.append(head)
            for event in items:
                old = by_id.get(event.moved_from)
                old = old if old and old.status == event.status == "open" else None
                name_of = accounts[event.account_id].name
                content = (event, name_of, old, countdown(event, now))
                before = self._rows.get(event.id)
                same = before and before[0] == content
                row = before[1] if same else self._make_row(event, accounts, now, old)
                rows[event.id] = (content, row)
                wanted.append(row)
        for i, widget in enumerate(wanted):
            if self._table_rows.indexOf(widget) != i:
                self._table_rows.insertWidget(i, widget)
                widget.show()  # không thì Qt để tới nhịp sau mới hiện, bảng nháy một cái
        while self._table_rows.count() > len(wanted):
            _drop(self._table_rows.takeAt(len(wanted)).widget())
        self._heads, self._rows = heads, rows
        self._table.setVisible(bool(groups))

    def _make_row(self, event: Event, accounts, now: datetime, old: Event | None) -> EventRow:
        account = accounts[event.account_id]
        row = EventRow(event, account, now, old)
        row.clicked.connect(lambda: self.open_account.emit(event.account_id))
        row.to_calendar.connect(lambda: open_google_calendar(self, event, account.name))
        # Nút nằm trong dòng sắp bị bỏ đi, nên chờ xử lý xong cú bấm đã
        row.status_changed.connect(self._set_status, Qt.ConnectionType.QueuedConnection)
        row.move_answered.connect(self._answer_move, Qt.ConnectionType.QueuedConnection)
        row.labels_changed.connect(self._set_labels, Qt.ConnectionType.QueuedConnection)
        return row

    def _show_companies(self, accounts: list[Account], events: list[Event]) -> None:
        now = datetime.now()
        stages = self._store.stages()
        reached = Counter(stages[a.id] for a in accounts if stages[a.id])
        counts = [f"{label} {reached[key]}" for key, label in STAGES.items() if reached[key]]
        self._reached.setText(", ".join(counts))
        self._reached.setVisible(bool(counts))
        summarized, news = self._store.last_summaries(), self._store.unread_news()
        upcoming: dict[int, Event] = {}
        for event in events:
            if event.status == "open" and event.when() >= now:
                upcoming.setdefault(event.account_id, event)
        cards = {}
        for account in sorted(accounts, key=lambda a: STAGE_ORDER.index(stages[a.id])):
            coming = upcoming.get(account.id)
            shown = (
                stages[account.id],
                self._view.status(account),
                coming,
                summarized.get(account.id),
                len(news.get(account.id, [])),
            )
            named = (account.name, account.url, account.stage_hint)
            content = (*shown, *named, countdown(coming, now) if coming else "")
            before = self._companies.get(account.id)
            same = before and before[0] == content
            cards[account.id] = (content, before[1] if same else self._make_card(account, shown))
        self._companies = cards
        old, self._cards = self._cards, [card for _content, card in cards.values()]
        for card in old:
            if card not in self._cards:
                self._grid.removeWidget(card)
                _drop(card)
        self._company_sheet.setVisible(bool(self._cards))
        if old != self._cards:
            self._place_cards(self._fitting_columns())

    def _make_card(self, account: Account, shown: tuple) -> CompanyCard:
        card = CompanyCard(account, *shown)
        card.stage.chosen.connect(self._set_stage, Qt.ConnectionType.QueuedConnection)
        card.stage.rejected.connect(self._reject_stage, Qt.ConnectionType.QueuedConnection)
        card.clicked.connect(lambda: self.open_account.emit(account.id))
        return card

    def _fitting_columns(self) -> int:
        return min(3, max(1, (self.viewport().width() - 48) // CARD_WIDTH))

    def _place_cards(self, columns: int) -> None:
        for column in range(max(columns, self._columns)):
            self._grid.setColumnStretch(column, 1 if column < columns else 0)
        for i, card in enumerate(self._cards):
            self._grid.addWidget(card, i // columns, i % columns)
            card.show()
        self._columns = columns

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._fitting_columns() != self._columns:
            self._place_cards(self._fitting_columns())

    def _refresh_all(self) -> None:
        self.refresh()
        self.changed.emit()

    def _set_status(self, event_id: int, status: str) -> None:
        event = next(e for e in self._store.events() if e.id == event_id)
        self._store.set_event_status(event_id, status)
        self._refresh_all()

        def undo() -> None:
            self._store.set_event_status(event_id, event.status)
            self._refresh_all()

        done = {"done": "Đã xong", "hidden": "Đã ẩn", "open": "Chuyển lại thành chưa xong"}[status]
        self.said.emit(f"{done}: {event.title}", undo)

    def _set_labels(self, event_id: int, track: str, topic: str) -> None:
        self._store.set_event_labels(event_id, track, topic)
        self._refresh_all()

    def _answer_move(self, event_id: int, moved: bool) -> None:
        self._store.answer_move(event_id, moved)
        self._refresh_all()

    def _set_stage(self, account_id: int, stage: str) -> None:
        self._store.set_stage(account_id, stage)
        self.refresh()

    def _reject_stage(self, account_id: int) -> None:
        self._store.reject_stage_hint(account_id)
        self.refresh()
