"""Màu, font, icon và stylesheet của app, sáng hoặc tối theo Windows.

Widget gọi màu theo vai trò ("muted", "danger"...), không ghi mã màu, để đổi được lúc app đang chạy.
"""

from functools import cache
from html import escape
from pathlib import Path

from PySide6.QtCore import QObject, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QLabel,
    QSizePolicy,
    QToolButton,
    QWidget,
)

ASSETS = (Path(__file__).parent / "assets").as_posix()

# Theme "Almanac" của skill Hallmark: giấy xám xanh, mực xanh đen, một màu hồng sen của hải đồ.
# side*: cột trái, là tấm mực đậm ở cả hai chế độ.
# rule: nét kẻ đậm, border: nét mảnh, frame: vạch chia khung.
DARK = {
    "side": "#03080f",
    "side_hover": "#131c23",
    "side_field": "#0c151c",
    "side_border": "#2d373f",
    "side_text": "#e7ecf0",
    "side_muted": "#a4acb3",
    "side_accent": "#f997c6",
    "side_danger": "#f9a08e",
    "side_deadline": "#f997c6",
    "side_selection": "#84d1af",
    "side_event": "#84bfe9",
    "side_good": "#84d1af",
    "base": "#111c25",
    "raised": "#1c2832",
    "hover": "#2c3843",
    "band": "#25323d",
    "weekend": "#24313b",
    "frame": "#3f4952",
    "urgent": "#482737",
    "border": "#3b454e",
    "rule": "#9ba6b1",
    "on_rule": "#050c13",
    "text": "#e7ecf0",
    "muted": "#b4bcc2",
    "placeholder": "#a4acb3",
    "disabled": "#6f757b",
    "fill": "#ae2175",
    "fill_hover": "#9c1667",
    "on_fill": "#fcf7f9",
    "star": "#ebc669",
    "banner": "#3b2e14",
    "on_banner": "#f1dca9",
    "user_bubble": "#284053",
    "scroll": "#4c545a",
    "scroll_hover": "#626a71",
    "check_border": "#737b83",
    "accent": "#f997c6",
    "danger": "#f9a08e",
    "deadline": "#f997c6",
    "selection": "#84d1af",
    "event": "#84bfe9",
    "good": "#84d1af",
}
LIGHT = {
    "side": "#081018",
    "side_hover": "#1c252d",
    "side_field": "#151e26",
    "side_border": "#37414a",
    "side_text": "#e7ecf0",
    "side_muted": "#a4acb3",
    "side_accent": "#f997c6",
    "side_danger": "#f9a08e",
    "side_deadline": "#f997c6",
    "side_selection": "#84d1af",
    "side_event": "#84bfe9",
    "side_good": "#84d1af",
    "base": "#ccd5de",
    "raised": "#ecf1f5",
    "hover": "#d7dfe6",
    "band": "#dae1e7",
    "weekend": "#dbe2e8",
    "frame": "#0e171f",
    "urgent": "#efd8e2",
    "border": "#b1b8bf",
    "rule": "#0e171f",
    "on_rule": "#eef2f6",
    "text": "#0a131a",
    "muted": "#3e464d",
    "placeholder": "#545c63",
    "disabled": "#80878d",
    "fill": "#930660",
    "fill_hover": "#76004b",
    "on_fill": "#fcf7f9",
    "star": "#ebc669",
    "banner": "#e9d6a3",
    "on_banner": "#31240e",
    "user_bubble": "#aec0d0",
    "scroll": "#989fa6",
    "scroll_hover": "#747b82",
    "check_border": "#575f66",
    "accent": "#8a085a",
    "danger": "#892218",
    "deadline": "#8a085a",
    "selection": "#0f513b",
    "event": "#0c4a7a",
    "good": "#0f513b",
}
# Màu nhạt của hải đồ cho ô chữ đại diện, chữ mực đậm nằm trên
AVATARS = ("#a9c6d6", "#d8c594", "#a9c8ae", "#dcb0c0", "#c3c9cf", "#e0b797", "#b9b7dc", "#9ccac6")
AVATAR_INK = "#0b1218"

# Times New Roman cho tiếng Việt. Nó không có chữ Nhật nên Qt lấy chữ Nhật ở font sau.
FONTS = ["Times New Roman", "Noto Sans JP", "Yu Gothic UI"]
ICON_FONTS = ["Segoe Fluent Icons", "Segoe MDL2 Assets"]  # có sẵn trên Windows 11, 10

GLYPHS = {
    "add": 0xE710,
    "back": 0xE72B,
    "calendar": 0xE787,
    "chat": 0xE8F2,
    "check": 0xE73E,
    "close": 0xE711,
    "copy": 0xE8C8,
    "dashboard": 0xF246,
    "delete": 0xE74D,
    "down": 0xE70D,
    "edit": 0xE70F,
    "external": 0xE8A7,
    "fit": 0xE9A6,
    "folder": 0xE8B7,
    "forward": 0xE72A,
    "hide": 0xED1A,
    "history": 0xE81C,
    "home": 0xE80F,
    "import": 0xE8B5,
    "key": 0xE8D7,
    "lock": 0xE72E,
    "more": 0xE712,
    "notes": 0xE70B,
    "person": 0xE77B,
    "refresh": 0xE72C,
    "search": 0xE721,
    "send": 0xE724,
    "settings": 0xE713,
    "star": 0xE734,
    "star_fill": 0xE735,
    "stop": 0xE71A,
    "tag": 0xE8EC,
    "undo": 0xE7A7,
    "up": 0xE70E,
    "warning": 0xE7BA,
}


class _Notifier(QObject):
    changed = Signal()  # vừa đổi sáng/tối: widget tự vẽ hình thì vẽ lại


notifier = _Notifier()
CHOICES = {"": "Theo Windows", "light": "Sáng", "dark": "Tối"}
_looks = (LIGHT, DARK)
_extra = None  # stylesheet thêm vào sau, khi chạy cùng vỏ HTML
_current = DARK
_choice = ""


def color(role: str) -> str:
    return _current[role]


def font(size: float, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    result = QFont()
    result.setFamilies(FONTS)
    result.setPointSizeF(size)
    result.setWeight(weight)
    return result


def _glyph(name: str, color: str, size: int) -> QPixmap:
    scale = 3  # đủ nét ở màn hình phóng 300%
    pixmap = QPixmap(size * scale, size * scale)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    icon_font = QFont()
    icon_font.setFamilies(ICON_FONTS)
    icon_font.setPixelSize(size * scale)
    painter.setFont(icon_font)
    painter.setPen(QColor(color))
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, chr(GLYPHS[name]))
    painter.end()
    pixmap.setDevicePixelRatio(scale)
    return pixmap


@cache
def _icon(name: str, normal: str, disabled: str, size: int) -> QIcon:
    result = QIcon(_glyph(name, normal, size))
    result.addPixmap(_glyph(name, disabled, size), QIcon.Mode.Disabled)
    return result


def icon(name: str, role: str = "text", size: int = 16) -> QIcon:
    return _icon(name, color(role), color("disabled"), size)


def set_icon(button: QAbstractButton, name: str, role: str = "text") -> None:
    """Nút nhớ tên icon và vai trò màu, nên icon tự đổi khi đổi sáng/tối."""
    button.setProperty("glyph", [name, role])
    button.setIcon(icon(name, role))


def set_tone(widget: QWidget, role: str) -> None:
    """Đổi màu chữ theo vai trò. Rỗng là trả về màu thường."""
    widget.setProperty("tone", role)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def initial(name: str) -> str:
    """Chữ đại diện cho công ty, bỏ phần 株式会社 mà công ty nào cũng có."""
    short = name.replace("株式会社", "").replace("（株）", "").replace("(株)", "").strip()
    return (short or name or "?")[0].upper()


def paint_avatar(painter: QPainter, rect: QRectF, name: str, account_id: int) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(AVATARS[account_id % len(AVATARS)]))
    painter.drawRect(rect)
    painter.setPen(QColor(AVATAR_INK))
    painter.setFont(font(rect.height() * 0.4, QFont.Weight.Bold))
    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, initial(name))
    painter.restore()


def avatar(name: str, account_id: int, size: int) -> QPixmap:
    pixmap = QPixmap(size * 3, size * 3)
    pixmap.setDevicePixelRatio(3)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    paint_avatar(painter, QRectF(0, 0, size, size), name, account_id)
    painter.end()
    return pixmap


@cache
def app_icon() -> QIcon:
    """Tờ lịch có dấu tích."""
    pixmap = QPixmap(256, 256)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(DARK["side_field"]))
    painter.drawRoundedRect(QRectF(12, 12, 232, 232), 28, 28)
    painter.setBrush(QColor(LIGHT["raised"]))
    painter.drawRect(QRectF(52, 60, 152, 144))
    painter.setBrush(QColor(LIGHT["fill"]))
    painter.drawRect(QRectF(52, 60, 152, 32))
    painter.drawPixmap(90, 106, 78, 78, _glyph("check", LIGHT["fill"], 78))
    painter.end()
    return QIcon(pixmap)


def tool_button(name: str, tip: str, slot=None, role: str = "text") -> QToolButton:
    button = QToolButton(toolTip=tip, autoRaise=True)
    set_icon(button, name, role)
    button.setAccessibleName(tip)
    button.setIconSize(QSize(16, 16))
    if slot:
        button.clicked.connect(lambda _=False: slot())
    return button


def plain_tip(text: str) -> str:
    """Tooltip tự đoán HTML, nên chữ đến từ trang web hoặc AI phải được thoát ký tự."""
    return f"<span>{escape(text).replace(chr(10), '<br>')}</span>" if text else ""


def clear_layout(layout) -> None:
    while item := layout.takeAt(0):
        if widget := item.widget():
            widget.hide()
            widget.deleteLater()
        elif item.layout():
            clear_layout(item.layout())
            item.layout().deleteLater()


class ElidedLabel(QLabel):
    """Nhãn một dòng, tự cắt bằng dấu … khi thiếu chỗ. Luôn là chữ thường, không phải HTML."""

    def __init__(self, text: str = "", name: str = ""):
        super().__init__(text, objectName=name)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setToolTip(plain_tip(text))

    def setText(self, text: str) -> None:
        super().setText(text)
        self.setToolTip(plain_tip(text))

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setPen(self.palette().color(QPalette.ColorRole.WindowText))
        text = self.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideRight, self.contentsRect().width()
        )
        painter.drawText(
            self.contentsRect(), self.alignment() | Qt.AlignmentFlag.AlignVCenter, text
        )


TONES = ("muted", "accent", "danger", "deadline", "selection", "event", "good")


def stylesheet(c: dict[str, str]) -> str:
    variant = "light" if c is _looks[0] else "dark"
    tones = "\n".join(
        f'QLabel[tone="{t}"], #muted[tone="{t}"], #eventTitle[tone="{t}"], #clock[tone="{t}"]'
        f" {{ color: {c[t]}; }}"
        for t in TONES
    )
    return f"""
QWidget {{ color: {c["text"]}; }}
QMainWindow, QDialog, QMessageBox {{ background: {c["base"]}; }}
#aiPanel, #center, #dashboard, #answers, #settings, #dashboardBody, #emptyPage {{
    background: {c["base"]};
}}
#bar, #aiHeader {{ background: {c["base"]}; border-bottom: 2px solid {c["frame"]}; }}
#aiPanel {{ border-left: 1px solid {c["frame"]}; }}
QSplitter::handle {{ background: {c["base"]}; }}
QSplitter::handle:hover {{ background: {c["accent"]}; }}
QToolTip {{
    background: {c["raised"]}; color: {c["text"]}; border: 1px solid {c["rule"]};
    padding: 5px 7px;
}}

QLabel#section {{ font-size: 14pt; font-weight: 600; }}
QLabel#muted, #muted {{ color: {c["muted"]}; }}
QLabel#barTitle {{ font-weight: 600; }}
QLabel#headline {{ font-size: 22pt; font-weight: 600; }}
QLabel#year {{ font-size: 16pt; color: {c["accent"]}; }}
#original {{ font-size: 9.5pt; color: {c["muted"]}; }}
#figure {{ color: {c["muted"]}; }}

QLineEdit, QPlainTextEdit, QComboBox, QDateEdit, QTimeEdit, QSpinBox {{
    background: {c["raised"]}; border: 1px solid {c["check_border"]}; border-radius: 2px;
    padding: 6px 8px;
    selection-background-color: {c["fill"]}; selection-color: {c["on_fill"]};
}}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QDateEdit:focus, QTimeEdit:focus,
QSpinBox:focus {{
    border-color: {c["accent"]};
}}
QLineEdit:disabled, QPlainTextEdit:disabled, QTimeEdit:disabled {{
    color: {c["disabled"]}; border-color: {c["border"]};
}}
QComboBox QLineEdit {{ border: none; padding: 0; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow, QDateEdit::down-arrow {{
    image: url("{ASSETS}/down-{variant}.svg"); width: 12px; height: 12px;
}}
QComboBox {{ combobox-popup: 0; }}
QComboBox QAbstractItemView {{
    background: {c["raised"]}; border: 1px solid {c["rule"]};
    selection-background-color: {c["hover"]}; selection-color: {c["text"]};
}}
QComboBox QAbstractItemView::item {{ min-height: 28px; padding: 0 8px; }}
QComboBox QAbstractItemView::item:selected {{ background: {c["hover"]}; color: {c["text"]}; }}

QPushButton {{
    background: transparent; border: 1px solid {c["rule"]}; border-radius: 2px;
    padding: 6px 14px; font-weight: 500;
}}
QPushButton:hover {{ background: {c["hover"]}; }}
QPushButton:pressed {{ background: {c["border"]}; }}
QPushButton:focus {{ border-color: {c["accent"]}; }}
QPushButton:disabled {{ color: {c["disabled"]}; border-color: {c["border"]}; }}
QPushButton#primary {{
    background: {c["fill"]}; color: {c["on_fill"]}; border: 1px solid {c["fill"]};
    font-weight: 600;
}}
QPushButton#primary:hover, QPushButton#primary:pressed {{ background: {c["fill_hover"]}; }}
QPushButton#primary:focus {{ border: 1px solid {c["text"]}; }}
QPushButton#primary:disabled {{
    background: transparent; color: {c["disabled"]}; border-color: {c["border"]};
}}
QPushButton#chip {{ padding: 4px 10px; border-color: {c["border"]}; }}
QPushButton#chip:hover, QPushButton#chip:focus {{ border-color: {c["rule"]}; }}
QPushButton#track {{ border-radius: 0; padding: 6px 14px; border-color: {c["rule"]}; }}
QPushButton#track:checked {{ background: {c["rule"]}; color: {c["on_rule"]}; }}
QPushButton#track:focus {{ border-color: {c["accent"]}; }}
QPushButton#companies::menu-indicator {{ image: none; width: 0; }}
QLabel#tag {{ border: 1px solid {c["border"]}; padding: 0 4px; font-size: 9pt; }}
QMenu QCheckBox {{ padding: 5px 22px 5px 8px; }}
QMenu QCheckBox:hover, QMenu QCheckBox:focus {{ background: {c["hover"]}; }}
QPushButton#filter {{ border: none; border-radius: 0; padding: 6px 12px; }}
QPushButton#filter:checked {{ background: {c["rule"]}; color: {c["on_rule"]}; }}
QPushButton#filter:focus {{ border: 1px solid {c["accent"]}; padding: 5px 11px; }}

QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 2px;
    padding: 5px; }}
QToolButton:hover {{ background: {c["hover"]}; }}
QToolButton:focus {{ border-color: {c["accent"]}; }}
QToolButton:checked {{ background: {c["raised"]}; }}
QToolButton::menu-indicator {{ image: none; }}

#side {{ background: {c["side"]}; }}
#side QLabel {{ color: {c["side_text"]}; }}
#side QLabel#section {{ font-size: 11pt; color: {c["side_muted"]}; }}
#side QLabel#mark {{ font-size: 15pt; font-weight: 700; }}
#side QLabel#markName {{ color: {c["side_muted"]}; }}
#side QLineEdit {{
    background: {c["side_field"]}; color: {c["side_text"]}; border-color: {c["side_border"]};
}}
#side QLineEdit:focus {{ border-color: {c["side_accent"]}; }}
#side QToolButton:hover {{ background: {c["side_hover"]}; }}
#side QToolButton:focus {{ border-color: {c["side_accent"]}; }}
#side QPushButton#nav {{
    background: transparent; color: {c["side_text"]}; border: 1px solid transparent;
    border-radius: 0; padding: 8px 10px; text-align: left; font-weight: 600;
}}
#side QPushButton#nav:hover {{ background: {c["side_hover"]}; }}
#side QPushButton#nav[keyboard="true"] {{ border-color: {c["side_accent"]}; }}
#side QPushButton#nav:checked {{ background: {c["base"]}; color: {c["text"]}; }}
#side QLabel#badge {{
    background: {c["fill"]}; color: {c["on_fill"]}; font-weight: 600;
    padding: 1px 6px;
}}
#side QScrollBar::handle:vertical {{ background: {c["side_border"]}; }}

#address {{ background: {c["raised"]}; border-radius: 2px; }}
#banner {{ background: {c["banner"]}; }}
#banner QLabel, #banner QPushButton {{ color: {c["on_banner"]}; }}
#banner QPushButton {{ border-color: {c["on_banner"]}; }}
#banner QPushButton:hover, #banner QToolButton:hover {{ background: transparent; }}
#banner QPushButton:hover {{ text-decoration: underline; }}
#findBar {{ background: {c["base"]}; border-bottom: 1px solid {c["border"]}; }}
#hoverCard {{ background: {c["raised"]}; border: 1px solid {c["rule"]}; border-radius: 2px; }}
#toast {{ background: {c["raised"]}; border: 1px solid {c["rule"]}; border-radius: 2px; }}
QProgressBar {{ background: transparent; border: none; }}
QProgressBar::chunk {{ background: {c["accent"]}; }}

QListWidget {{ background: transparent; border: none; outline: none; }}
QMenu {{ background: {c["raised"]}; border: 1px solid {c["rule"]}; padding: 4px; }}
QMenu::item {{ padding: 6px 22px 6px 10px; }}
QMenu::item:selected {{ background: {c["hover"]}; }}
QMenu::item:disabled {{ color: {c["disabled"]}; }}
QMenu::separator {{ height: 1px; background: {c["border"]}; margin: 4px 6px; }}
QMenu::icon {{ padding-left: 8px; }}

QScrollArea {{ background: transparent; border: none; }}
#aiPanel QScrollArea > QWidget > QWidget {{ background: {c["base"]}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {c["scroll"]}; min-height: 30px; margin: 0 2px; }}
QScrollBar::handle:vertical:hover {{ background: {c["scroll_hover"]}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
    background: none; border: none; height: 0;
}}

#sheet, #answerCard, #report, #aiBubble {{
    background: {c["raised"]}; border: none; border-top: 2px solid {c["rule"]};
}}
#userBubble {{ background: {c["user_bubble"]}; }}
#groupHead {{ background: {c["band"]}; border-bottom: 1px solid {c["border"]}; }}
#groupHead QLabel {{ font-weight: 600; }}
#groupHead QLabel[tone="deadline"] {{ color: {c["deadline"]}; }}
#eventRow, #companyCard {{
    background: transparent; border: 1px solid transparent;
    border-bottom: 1px solid {c["border"]};
}}
#eventRow[urgent="true"] {{ background: {c["urgent"]}; }}
#eventRow:hover, #companyCard:hover {{ background: {c["hover"]}; }}
#eventRow:focus, #companyCard:focus {{ border: 1px solid {c["accent"]}; }}
#reportRow {{ background: transparent; border: 1px solid transparent; }}
#reportRow:hover {{ background: {c["hover"]}; }}
#reportRow:focus {{ border-color: {c["accent"]}; }}
#eventDay {{ font-size: 23pt; font-weight: 600; }}
QLabel#topic {{ font-size: 13pt; font-weight: 600; }}
#eventTitle {{ font-size: 12.5pt; font-weight: 600; }}
#clock {{ font-size: 12.5pt; font-weight: 600; }}
QPushButton#stage {{
    background: transparent; color: {c["text"]}; border: 1px solid {c["border"]};
    padding: 3px 9px; font-weight: 400;
}}
QPushButton#stage:hover, QPushButton#stage:focus {{ border-color: {c["accent"]}; }}
QPushButton#stage::menu-indicator {{ image: none; width: 0; }}
QPushButton#stage[tone="selection"] {{
    color: {c["selection"]}; border-color: {c["selection"]};
}}
QCheckBox {{ color: {c["muted"]}; spacing: 7px; }}
QCheckBox::indicator {{
    width: 14px; height: 14px; border: 1px solid {c["check_border"]}; border-radius: 2px;
    background: {c["raised"]};
}}
QCheckBox::indicator:hover, QCheckBox::indicator:focus {{ border-color: {c["accent"]}; }}
QCheckBox::indicator:checked {{
    background: {c["fill"]}; border-color: {c["fill"]}; image: url("{ASSETS}/check.svg");
}}
{tones}
"""


def _wanted(app: QApplication) -> dict[str, str]:
    light = _choice == "light"
    if not _choice:
        light = app.styleHints().colorScheme() == Qt.ColorScheme.Light
    return _looks[0] if light else _looks[1]


def _follow(app: QApplication) -> None:
    """Vẽ lại cả app khá chậm, nên chỉ làm khi màu thật sự đổi."""
    if _wanted(app) is not _current:
        _restyle(app)


def _restyle(app: QApplication) -> None:
    global _current
    _current = _wanted(app)
    palette = QPalette()
    for role, name in (
        (QPalette.ColorRole.Window, "base"),
        (QPalette.ColorRole.WindowText, "text"),
        (QPalette.ColorRole.Base, "raised"),
        (QPalette.ColorRole.AlternateBase, "hover"),
        (QPalette.ColorRole.Text, "text"),
        (QPalette.ColorRole.Button, "raised"),
        (QPalette.ColorRole.ButtonText, "text"),
        (QPalette.ColorRole.PlaceholderText, "placeholder"),
        (QPalette.ColorRole.Highlight, "fill"),
        (QPalette.ColorRole.HighlightedText, "on_fill"),
        (QPalette.ColorRole.Link, "accent"),
    ):
        palette.setColor(role, QColor(color(name)))
    app.setPalette(palette)
    app.setStyleSheet(stylesheet(_current) + (_extra(_current) if _extra else ""))
    for widget in app.allWidgets():
        if glyph := widget.property("glyph"):
            widget.setIcon(icon(*glyph))
    notifier.changed.emit()


def use_look(light: dict[str, str], dark: dict[str, str], fonts: list[str], extra=None) -> None:
    """Đổi bảng màu và font của phần Qt, gọi trước apply(). Vỏ HTML dùng để hộp thoại cùng màu.

    extra(màu) trả về stylesheet nối thêm vào cuối."""
    global _looks, _current, _extra
    _looks, _current, _extra = (light, dark), dark, extra
    FONTS[:] = fonts


def is_dark() -> bool:
    return _current is _looks[1]


def choose(app: QApplication, choice: str) -> None:
    """Đổi giữa theo Windows, luôn sáng, luôn tối."""
    global _choice
    if choice == _choice or choice not in CHOICES:
        return
    _choice = choice
    # Để thanh tiêu đề của Windows cùng màu với app
    schemes = {"light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark}
    app.styleHints().setColorScheme(schemes.get(choice, Qt.ColorScheme.Unknown))
    _follow(app)


def apply(app: QApplication) -> None:
    """Theo chế độ sáng/tối của Windows, và đổi theo ngay khi người dùng đổi."""
    app.setStyle("Fusion")
    app.setFont(font(11))
    app.setWindowIcon(app_icon())
    _restyle(app)
    app.styleHints().colorSchemeChanged.connect(lambda _scheme: _follow(app))
