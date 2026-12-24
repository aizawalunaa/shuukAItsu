"""Danh sách công ty bên trái: ảnh chữ cái, tên, một dòng thông tin, dấu yêu thích."""

from datetime import datetime

from PySide6.QtCore import QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QStyle, QStyledItemDelegate

from ..autologin import MAX_FAILS
from ..i18n import moment, t
from ..store import Account, Event
from . import theme

ID_ROLE = Qt.ItemDataRole.UserRole
ACCOUNT_ROLE = ID_ROLE + 1
DETAIL_ROLE = ID_ROLE + 2
COLOR_ROLE = ID_ROLE + 3
NEWS_ROLE = ID_ROLE + 4


def countdown(event: Event, today: datetime | None = None) -> str:
    today = today or datetime.now()
    if event.when() < today:
        return t("đã qua")
    days = (event.when().date() - today.date()).days
    return {0: t("hôm nay"), 1: t("ngày mai")}.get(days) or t("còn {n} ngày", n=days)


def detail(account: Account, upcoming: Event | None) -> tuple[str, str]:
    """Dòng thông tin quan trọng nhất và vai trò màu của nó."""
    if account.registering:
        return t("Đang đăng ký"), "accent"
    if account.login_fails >= MAX_FAILS:
        return t("Đăng nhập thất bại, cần kiểm tra"), "danger"
    if not account.url:
        return t("Chưa có URL"), "muted"
    if upcoming:
        return f"{countdown(upcoming)}: {upcoming.title}", upcoming.kind
    if account.note:
        return account.note, "muted"
    if account.last_viewed:
        return t("Xem lần cuối {when}", when=moment(account.last_viewed)), "muted"
    return t("Chưa mở lần nào"), "muted"


class _Delegate(QStyledItemDelegate):
    def sizeHint(self, _option, _index) -> QSize:
        return QSize(100, 54)

    def paint(self, painter: QPainter, option, index) -> None:
        account: Account = index.data(ACCOUNT_ROLE)
        painter.save()
        box = option.rect.adjusted(8, 1, 0, -1)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        # Dòng đang mở cùng màu với trang bên cạnh, như tab chỉ mục của một cuốn sổ
        prefix = "" if selected else "side_"
        if selected:
            painter.fillRect(box, QColor(theme.color("base")))
        elif option.state & QStyle.StateFlag.State_MouseOver:
            painter.fillRect(box, QColor(theme.color("side_hover")))

        picture = QRectF(box.left() + 10, box.top() + (box.height() - 32) / 2, 32, 32)
        theme.paint_avatar(painter, picture, account.name, account.id)

        right = box.right() - 10
        if account.favorite:
            star = QRect(right - 13, box.top() + 10, 13, 13)
            theme.icon("star_fill", "accent" if selected else "star", 13).paint(painter, star)
            right -= 19
        if news := index.data(NEWS_ROLE):  # số dòng mới chưa xem
            font = theme.font(9, QFont.Weight.DemiBold)
            width = QFontMetrics(font).horizontalAdvance(str(news)) + 9
            tag = QRect(right - width, box.top() + 9, width, 16)
            painter.fillRect(tag, QColor(theme.color("fill")))
            painter.setFont(font)
            painter.setPen(QColor(theme.color("on_fill")))
            painter.drawText(tag, Qt.AlignmentFlag.AlignCenter, str(news))
            right -= width + 6

        left = box.left() + 52
        name_font = theme.font(10, QFont.Weight.DemiBold)
        role = index.data(COLOR_ROLE)
        lines = (
            (account.name, name_font, "text", box.top() + 7, right),
            (index.data(DETAIL_ROLE), theme.font(10), role, box.top() + 27, box.right() - 10),
        )
        for text, font, color, top, end in lines:
            painter.setFont(font)
            painter.setPen(QColor(theme.color(prefix + color)))
            shown = QFontMetrics(font).elidedText(text, Qt.TextElideMode.ElideRight, end - left)
            painter.drawText(QRect(left, top, end - left, 19), Qt.AlignmentFlag.AlignVCenter, shown)
        painter.restore()


class CompanyList(QListWidget):
    def __init__(self):
        super().__init__()
        self.setItemDelegate(_Delegate(self))
        self.setMouseTracking(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.setAccessibleName("Danh sách công ty")

    def show_accounts(
        self,
        accounts: list[Account],
        upcoming: dict[int, Event],
        news: dict[int, list[str]],
        selected: int | None,
    ) -> None:
        scroll = self.verticalScrollBar().value()
        self.clear()
        for account in accounts:
            text, color = detail(account, upcoming.get(account.id))
            item = QListWidgetItem(account.name)
            item.setData(ID_ROLE, account.id)
            item.setData(ACCOUNT_ROLE, account)
            item.setData(DETAIL_ROLE, text)
            item.setData(COLOR_ROLE, color)
            item.setData(NEWS_ROLE, len(news.get(account.id, [])))
            fresh = f"{len(news[account.id])} dòng mới" if account.id in news else ""
            lines = filter(None, [account.name, fresh, text, account.note])
            item.setToolTip(theme.plain_tip("\n".join(lines)))
            self.addItem(item)
            if account.id == selected:
                self.setCurrentItem(item)
        self.verticalScrollBar().setValue(scroll)

    def first_shown(self) -> QListWidgetItem | None:
        items = (self.item(i) for i in range(self.count()))
        return next((item for item in items if not item.isHidden()), None)

    def filter(self, text: str) -> None:
        needle = text.strip().casefold()
        for i in range(self.count()):
            account: Account = self.item(i).data(ACCOUNT_ROLE)
            self.item(i).setHidden(needle not in f"{account.name}\n{account.note}".casefold())
