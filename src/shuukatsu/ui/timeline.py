"""Biểu đồ các tuần tới: mỗi việc cắm một vạch ở đúng ngày giờ của nó."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QWidget

from ..store import EVENT_KINDS, Account, Event
from . import theme
from .company_list import countdown

DAY_WIDTH = 22  # bề ngang tối thiểu của một ngày
LANE = 25
MAX_LANES = 5
TILE = 16
LABEL_WIDTH = 150
TOP, AXIS = 12, 44
CARD_WIDTH = 340


@dataclass
class Mark:
    event: Event
    account: Account
    x: float
    text: str = ""  # rỗng là chỉ còn chỗ cho ô chữ đại diện
    width: float = TILE
    lane: int = 0


def days_shown(width: float) -> int:
    """Số ngày tròn tuần vừa với bề ngang, từ 2 tới 6 tuần."""
    return max(14, min(42, int(width // DAY_WIDTH) // 7 * 7))


def _stack(marks: list[Mark]) -> int:
    """Chữ nằm bên phải vạch, nên việc sớm hơn ở tầng cao hơn mọi việc mà chữ của nó che."""
    for i in reversed(range(len(marks))):
        end = marks[i].x + marks[i].width + 6
        marks[i].lane = 1 + max((m.lane for m in marks[i + 1 :] if m.x <= end), default=-1)
    return max((m.lane for m in marks), default=0) + 1


def place(marks: list[Mark]) -> int:
    """Xếp tầng để vạch của việc này không cắt qua chữ của việc khác. Trả về số tầng.

    Quá nhiều tầng thì bỏ bớt chữ: việc xa bỏ trước việc gần, hạn chót bỏ sau cùng.
    """
    marks.sort(key=lambda m: m.x)
    if (lanes := _stack(marks)) <= MAX_LANES:
        return lanes
    labels = [(mark, mark.text, mark.width) for mark in marks]
    for mark in marks:
        mark.text, mark.width = "", TILE
    # Cho chữ hiện lại dần, việc quan trọng trước, chừng nào còn đủ tầng
    labels.sort(key=lambda label: (label[0].event.kind != "deadline", label[0].x))
    for mark, text, width in labels:
        mark.text, mark.width = text, width
        if _stack(marks) > MAX_LANES:
            mark.text, mark.width = "", TILE
    lanes = _stack(marks)
    for mark in marks:  # quá dày, đành cho chồng lên nhau ở tầng trên cùng
        mark.lane = min(mark.lane, MAX_LANES - 1)
    return min(lanes, MAX_LANES)


class HoverCard(QFrame):
    """Chi tiết của việc đang chỉ vào.

    Không dùng tooltip của Qt: nó bắt đứng yên khoảng 0,7 giây mới hiện, sang việc khác lại chờ lại.
    """

    def __init__(self):
        super().__init__(objectName="hoverCard", visible=False)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedWidth(CARD_WIDTH)
        self._picture = QLabel()
        self._company = QLabel(objectName="muted")
        self._title = QLabel(objectName="eventTitle", wordWrap=True)
        self._when = QLabel()
        self._original = QLabel(objectName="original", wordWrap=True)
        for label in (self._company, self._title, self._when, self._original):
            label.setTextFormat(Qt.TextFormat.PlainText)  # chữ từ trang web và AI
        layout = QGridLayout(self)
        layout.setContentsMargins(12, 10, 12, 11)
        layout.setHorizontalSpacing(8)
        layout.setVerticalSpacing(4)
        layout.setColumnStretch(1, 1)
        layout.addWidget(self._picture, 0, 0)
        layout.addWidget(self._company, 0, 1)
        for row, label in enumerate((self._title, self._when, self._original), start=1):
            layout.addWidget(label, row, 0, 1, 2)
        for label in (self._company, self._title, self._when, self._original):
            label.setTextFormat(Qt.TextFormat.PlainText)

    def show_mark(self, mark: Mark, now: datetime) -> None:
        event = mark.event
        self._picture.setPixmap(theme.avatar(mark.account.name, mark.account.id, 18))
        self._company.setText(mark.account.name)
        self._title.setText(event.title)
        when = f"{event.when():%d/%m} {event.time}".strip()
        self._when.setText(f"{EVENT_KINDS[event.kind]}, {when}, {countdown(event, now)}")
        theme.set_tone(self._when, event.kind)
        extra = event.original if event.original != event.title else ""
        self._original.setText(extra)
        self._original.setVisible(bool(extra))
        self.adjustSize()

    def text(self) -> str:
        labels = (self._company, self._title, self._when, self._original)
        return "\n".join(label.text() for label in labels if label.text())


class Timeline(QWidget):
    open_account = Signal(int)

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self._items: list[tuple[Event, Account]] = []
        self._now = datetime.now()
        self._marks: list[Mark] = []
        self._hovered: Mark | None = None
        self._drawn: QPixmap | None = None  # biểu đồ đã vẽ, để rê chuột không phải vẽ lại hết
        self.card = HoverCard()
        self._arrange()
        theme.notifier.changed.connect(self._redraw)

    def show_events(self, items: list[tuple[Event, Account]], now: datetime) -> None:
        self._items, self._now = items, now
        self._arrange()

    @property
    def marks(self) -> list[Mark]:
        return self._marks

    def _midnight(self) -> datetime:
        return self._now.replace(hour=0, minute=0, second=0, microsecond=0)

    def _arrange(self) -> None:
        self._days = days_shown(self.width())
        self._step = self.width() / self._days
        start, end = self._midnight(), self._midnight() + timedelta(days=self._days)
        metrics = QFontMetricsF(theme.font(10))
        self.leave_mark()
        self._marks = []
        for event, account in self._items:
            when = event.when()
            if event.status != "open" or not self._now <= when < end:
                continue
            x = (when - start) / timedelta(days=1) * self._step
            mark = Mark(event, account, min(x, self.width() - TILE - 2))
            room = min(LABEL_WIDTH, self.width() - mark.x - TILE - 10)
            if room >= 40:
                mark.text = metrics.elidedText(event.title, Qt.TextElideMode.ElideRight, room)
                mark.width = TILE + 5 + metrics.horizontalAdvance(mark.text)
            self._marks.append(mark)
        lanes = place(self._marks)
        self._axis_y = TOP + max(2, lanes) * LANE + 4
        self.setFixedHeight(int(self._axis_y + AXIS))
        self.setAccessibleName(
            f"Biểu đồ {self._days} ngày tới, {len(self._marks)} việc. Chi tiết ở bảng bên dưới."
        )
        self._redraw()

    def _redraw(self) -> None:
        self._drawn = None
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self._arrange()

    # --- vẽ ---
    def _label_top(self, mark: Mark) -> float:
        return self._axis_y - 8 - (mark.lane + 1) * LANE + (LANE - TILE) / 2

    def paintEvent(self, _event) -> None:
        ratio = self.devicePixelRatioF()
        if self._drawn is None or self._drawn.devicePixelRatioF() != ratio:
            self._drawn = QPixmap(self.size() * ratio)
            self._drawn.setDevicePixelRatio(ratio)
            self._drawn.fill(QColor(theme.color("raised")))
            painter = QPainter(self._drawn)
            self._paint_chart(painter)
            painter.end()
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._drawn)
        if self._hovered:
            self._paint_mark(painter, self._hovered)
        painter.end()

    def _paint_chart(self, painter: QPainter) -> None:
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self._paint_days(painter)
        for mark in self._marks:
            self._paint_mark(painter, mark)
        if not self._marks:
            painter.setFont(theme.font(11))
            painter.setPen(QColor(theme.color("muted")))
            area = QRectF(0, 0, self.width(), self._axis_y)
            weeks = self._days // 7
            painter.drawText(
                area, Qt.AlignmentFlag.AlignCenter, f"Chưa có ngày nào trong {weeks} tuần tới"
            )

    def _paint_days(self, painter: QPainter) -> None:
        start, y = self._midnight(), self._axis_y
        for i in range(self._days):
            if (start + timedelta(days=i)).weekday() >= 5:
                box = QRectF(i * self._step, 0, self._step, y)
                painter.fillRect(box, QColor(theme.color("weekend")))
        painter.fillRect(QRectF(0, y, self.width(), 2), QColor(theme.color("rule")))

        font = theme.font(10)
        for i in range(self._days):
            day = start + timedelta(days=i)
            box = QRectF(i * self._step, y + 5, self._step, 17)
            if i == 0:  # hôm nay: ô mực đặc
                painter.fillRect(box, QColor(theme.color("rule")))
            painter.setFont(font)
            painter.setPen(QColor(theme.color("on_rule" if i == 0 else "text")))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, str(day.day))
            # Tên tháng ở đầu biểu đồ và ở ngày 1, bỏ ở đầu nếu ngày 1 quá gần
            if day.day == 1 or (i == 0 and (day + timedelta(days=3)).month == day.month):
                painter.setPen(QColor(theme.color("muted")))
                left = QRectF(i * self._step + (4 if i else 0), y + 24, 90, 17)
                painter.drawText(left, Qt.AlignmentFlag.AlignVCenter, f"tháng {day.month}")

    def _paint_mark(self, painter: QPainter, mark: Mark) -> None:
        tone = QColor(theme.color(mark.event.kind))
        top = self._label_top(mark)
        urgent = mark.event.kind == "deadline"
        painter.setPen(QPen(tone, 2 if urgent else 1))
        painter.drawLine(QPointF(mark.x, top), QPointF(mark.x, self._axis_y))
        # Hạn chót là ô đặc, việc khác là ô rỗng: không chỉ phân biệt bằng màu
        foot = QRectF(mark.x - 3.5, self._axis_y - 8, 7, 7)
        painter.fillRect(foot, tone)
        if not urgent:
            painter.fillRect(foot.adjusted(1.5, 1.5, -1.5, -1.5), QColor(theme.color("raised")))
        if mark is self._hovered:
            box = QRectF(mark.x, top - 3, mark.width + 8, TILE + 6)
            painter.fillRect(box, QColor(theme.color("hover")))
        tile = QRectF(mark.x + 1, top, TILE, TILE)
        theme.paint_avatar(painter, tile, mark.account.name, mark.account.id)
        if mark.text:
            painter.setFont(
                theme.font(10, QFont.Weight.DemiBold if urgent else QFont.Weight.Normal)
            )
            painter.setPen(tone if urgent else QColor(theme.color("text")))
            box = QRectF(tile.right() + 5, top - 2, mark.width + 20, TILE + 4)
            painter.drawText(box, Qt.AlignmentFlag.AlignVCenter, mark.text)

    # --- chuột ---
    def mark_at(self, point: QPointF) -> Mark | None:
        for mark in self._marks:
            label = QRectF(mark.x, self._label_top(mark) - 4, mark.width + 6, TILE + 8)
            stem = QRectF(mark.x - 5, label.top(), 10, self._axis_y - label.top() + 2)
            if label.contains(point) or stem.contains(point):
                return mark
        return None

    def _hover(self, mark: Mark | None) -> None:
        if mark is not self._hovered:
            self._hovered = mark
            shape = Qt.CursorShape.PointingHandCursor if mark else Qt.CursorShape.ArrowCursor
            self.setCursor(shape)
            self.update()
            if mark:
                self._show_card(mark)
            else:
                self.card.hide()

    def leave_mark(self) -> None:
        self._hover(None)

    def _show_card(self, mark: Mark) -> None:
        """Đặt ngay dưới trục ngày để không che việc nào khác trên biểu đồ."""
        window = self.window()
        if self.card.parentWidget() is not window:
            self.card.setParent(window)
        self.card.show_mark(mark, self._now)
        left = self.mapTo(window, QPoint(int(mark.x), 0)).x()
        left = max(8, min(left, window.width() - self.card.width() - 8))
        top = self.mapTo(window, QPoint(0, self.height())).y() + 2
        if top + self.card.height() > window.height():
            top = self.mapTo(window, QPoint(0, 0)).y() - self.card.height() - 6
        self.card.move(left, max(0, top))
        self.card.show()
        self.card.raise_()

    def mouseMoveEvent(self, event) -> None:
        self._hover(self.mark_at(event.position()))

    def leaveEvent(self, _event) -> None:
        self.leave_mark()

    def hideEvent(self, _event) -> None:
        self.leave_mark()

    def mouseReleaseEvent(self, event) -> None:
        mark = self.mark_at(event.position())
        if mark and event.button() == Qt.MouseButton.LeftButton:
            self.open_account.emit(mark.account.id)
