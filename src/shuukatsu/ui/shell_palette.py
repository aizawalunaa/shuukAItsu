"""Màu của hộp thoại và các trang Qt khi chạy cùng vỏ HTML, lấy thẳng từ tokens.css."""

import math
import re
from functools import cache
from pathlib import Path

TOKENS = Path(__file__).parent / "shell" / "tokens.css"
FONTS = ["Segoe UI Variable Text", "Segoe UI", "Noto Sans JP", "Yu Gothic UI"]

# Vai trò trong theme.py: token trong tokens.css
ROLES = {
    "side": "paper-2",
    "side_hover": "paper-3",
    "side_field": "raised",
    "side_border": "rule",
    "side_text": "ink",
    "side_muted": "muted",
    "side_accent": "accent",
    "side_danger": "error",
    "side_deadline": "accent",
    "side_selection": "good",
    "side_event": "ink-2",
    "side_good": "good",
    "base": "paper",
    "raised": "raised",
    "hover": "paper-3",
    "band": "paper-2",
    "weekend": "paper-2",
    "frame": "rule",
    "urgent": "accent-soft",
    "border": "rule",
    "rule": "ink-2",
    "on_rule": "paper",
    "text": "ink",
    "muted": "muted",
    "placeholder": "muted",
    "disabled": "edge",
    "fill": "ink",
    "fill_hover": "ink-2",
    "on_fill": "paper",
    "star": "accent",
    "banner": "accent-soft",
    "on_banner": "ink",
    "user_bubble": "paper-3",
    "scroll": "edge",
    "scroll_hover": "muted",
    "check_border": "edge",
    "accent": "accent",
    "danger": "error",
    "deadline": "accent",
    "selection": "good",
    "event": "ink-2",
    "good": "good",
}

_COLOR = re.compile(r"--color-([\w-]+):\s*oklch\(([\d.]+)%\s+([\d.]+)\s+([\d.]+)\)")


def to_hex(lightness: float, chroma: float, hue: float) -> str:
    a, b = chroma * math.cos(math.radians(hue)), chroma * math.sin(math.radians(hue))
    long = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
    medium = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
    short = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
    linear = (
        4.0767416621 * long - 3.3077115913 * medium + 0.2309699292 * short,
        -1.2684380046 * long + 2.6097574011 * medium - 0.3413193965 * short,
        -0.0041960863 * long - 0.7034186147 * medium + 1.7076147010 * short,
    )
    channels = (
        12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055
        for x in (min(1.0, max(0.0, x)) for x in linear)
    )
    return "#" + "".join(f"{round(255 * x):02x}" for x in channels)


@cache
def tokens() -> tuple[dict[str, str], dict[str, str]]:
    """Màu sáng, màu tối, theo tên token."""
    light, dark = TOKENS.read_text(encoding="utf-8").split('[data-mode="dark"]')

    def read(css: str) -> dict[str, str]:
        return {
            name: to_hex(float(l_) / 100, float(c), float(h))
            for name, l_, c, h in _COLOR.findall(css)
        }

    return read(light), read(light) | read(dark)


@cache
def easing(name: str) -> tuple[float, ...]:
    """Bốn số của một đường cong, để phần Qt chuyển động cùng nhịp với vỏ."""
    css = TOKENS.read_text(encoding="utf-8")
    found = re.search(rf"--{name}: cubic-bezier\(([^)]+)\)", css)
    return tuple(float(x) for x in found[1].split(","))


def palettes() -> tuple[dict[str, str], dict[str, str]]:
    light, dark = tokens()
    return (
        {role: light[name] for role, name in ROLES.items()},
        {role: dark[name] for role, name in ROLES.items()},
    )


def dialogs(c: dict[str, str]) -> str:
    """Bo góc, viền, khoảng cách của hộp thoại và menu Qt, theo cùng cỡ với tokens.css."""
    fields = "QLineEdit, QPlainTextEdit, QComboBox, QDateEdit, QTimeEdit, QSpinBox"
    # Windows đặt font riêng cho menu, danh sách, hộp hỏi, có khi là font chữ Nhật răng cưa.
    # Font đặt bằng setFont bị Windows đặt lại lúc đổi sáng tối, nên phải ghi ở đây.
    fonts = ", ".join(f'"{name}"' for name in FONTS)
    return f"""
QMenu, QAbstractItemView, QMessageBox QLabel, QMessageBox QPushButton, QToolTip {{
    font-family: {fonts}; font-size: 10.5pt;
}}
{fields} {{ border-radius: 6px; padding: 7px 11px; }}
QPushButton {{
    border-color: {c["border"]}; border-radius: 6px; padding: 7px 16px; font-weight: 600;
}}
QCheckBox {{ color: {c["text"]}; }}
QCheckBox::indicator {{ border-radius: 4px; }}
QMessageBox QLabel#qt_msgboxex_icon_label {{ min-width: 0; max-width: 0; }}
QMessageBox QLabel#qt_msgbox_label {{ min-width: 280px; padding: 12px 12px 8px 0; }}
QMenu {{ border-color: {c["border"]}; padding: 6px; }}
QMenu::item {{ border-radius: 6px; padding: 7px 24px 7px 10px; }}
QComboBox QAbstractItemView, QToolTip {{ border-color: {c["border"]}; }}
"""
