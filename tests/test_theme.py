"""Sáng/tối theo Windows: chữ phải đọc được, và đổi được khi app đang mở."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

from shuukatsu.ui import theme

TONES = ("accent", "danger", "deadline", "selection", "event", "good")


def _contrast(a: str, b: str) -> float:
    def light(value: str) -> float:
        parts = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
                 for c in QColor(value).getRgbF()[:3]]  # fmt: skip
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]

    high, low = sorted((light(a), light(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("name", ["DARK", "LIGHT"])
def test_text_is_readable(name):
    colors = getattr(theme, name)
    pairs = [
        (text, back)
        for text in ("text", "muted", *TONES)
        for back in ("base", "raised", "hover", "band", "weekend", "urgent")
    ]
    pairs += [
        (f"side_{text}", back)
        for text in ("text", "muted", *TONES)
        for back in ("side", "side_hover", "side_field")
    ]
    pairs += [("placeholder", "raised"), ("on_fill", "fill"), ("on_fill", "fill_hover"),
              ("on_rule", "rule"), ("on_banner", "banner"),
              ("text", "user_bubble")]  # fmt: skip
    weak = {p: round(_contrast(colors[p[0]], colors[p[1]]), 2) for p in pairs}
    assert {p: v for p, v in weak.items() if v < 4.5} == {}


def test_avatar_letters_are_readable():
    assert min(_contrast(theme.AVATAR_INK, tile) for tile in theme.AVATARS) >= 7


def test_palettes_have_the_same_roles():
    assert theme.DARK.keys() == theme.LIGHT.keys()


def test_switches_while_open(qapp, window, monkeypatch):
    class Hints:
        scheme = Qt.ColorScheme.Light

        def colorScheme(self):
            return self.scheme

    hints = Hints()

    class App:
        """QApplication thật, chỉ thay chế độ sáng/tối của Windows."""

        def __getattr__(self, name):
            return getattr(qapp, name)

        def styleHints(self):
            return hints

    def icon_color():
        image = window.ai_toggle.icon().pixmap(16, 16).toImage()
        spots = [
            image.pixelColor(x, y) for x in range(image.width()) for y in range(image.height())
        ]
        return max(spots, key=lambda c: c.alpha()).lightness()

    try:
        theme._restyle(App())
        assert theme.color("base") == theme.LIGHT["base"]
        assert window.palette().window().color() == QColor(theme.LIGHT["base"])
        assert icon_color() < 100
        hints.scheme = Qt.ColorScheme.Dark
        theme._restyle(App())
        assert window.palette().window().color() == QColor(theme.DARK["base"])
        assert icon_color() > 150
    finally:
        theme._restyle(qapp)


def test_choosing_a_colour_restyles_once(qapp, window, monkeypatch):
    calls = []
    real = theme._restyle
    monkeypatch.setattr(theme, "_restyle", lambda app: (calls.append(1), real(app)))
    other = "light" if theme.color("base") == theme.DARK["base"] else "dark"
    theme.choose(qapp, other)
    qapp.processEvents()
    assert len(calls) == 1
    assert theme.color("base") == {"light": theme.LIGHT, "dark": theme.DARK}[other]["base"]
