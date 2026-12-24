"""Cuộn êm và chặn đổi nhầm cài đặt bằng con lăn chuột."""

import ctypes
import sys

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPointF, QPropertyAnimation, QRect
from PySide6.QtWidgets import QAbstractScrollArea, QWidget

NOTCH = 120  # một nấc con lăn. Bàn di chuột gửi số nhỏ hơn và đã êm sẵn
PIXELS = 110  # một nấc cuộn chừng này
DURATION = 170
_CLIENT_AREA_ANIMATION = 0x1042


def animations_on() -> bool:
    """Theo mục Hiệu ứng ảnh động trong cài đặt Trợ năng của Windows."""
    if sys.platform != "win32":
        return True
    on = ctypes.c_int(1)
    ctypes.windll.user32.SystemParametersInfoW(_CLIENT_AREA_ANIMATION, 0, ctypes.byref(on), 0)
    return bool(on.value)


class SmoothScroll(QObject):
    """Con lăn chuột trượt tới chỗ mới thay vì nhảy tới."""

    def __init__(self, area: QAbstractScrollArea):
        super().__init__(area)
        self._bar = area.verticalScrollBar()
        self._slide = QPropertyAnimation(self._bar, b"value", self)
        self._slide.setDuration(DURATION)
        self._slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._bar.sliderPressed.connect(self._slide.stop)
        area.viewport().installEventFilter(self)

    def eventFilter(self, _watched, event) -> bool:
        if event.type() != QEvent.Type.Wheel:
            return False
        turn = event.angleDelta().y()
        if event.modifiers() or abs(turn) < NOTCH or not animations_on():
            self._slide.stop()
            return False
        sliding = self._slide.state() == QPropertyAnimation.State.Running
        start = self._slide.endValue() if sliding else self._bar.value()
        end = round(start - turn / NOTCH * PIXELS)
        end = max(self._bar.minimum(), min(self._bar.maximum(), end))
        if end != self._bar.value():
            self._slide.stop()
            self._slide.setStartValue(self._bar.value())
            self._slide.setEndValue(end)
            self._slide.start()
        event.accept()
        return True


class Glide(QObject):
    """Khung trượt tới chỗ mới. Trang web bên trong chỉ đổi cỡ một lần cho cả quãng."""

    def __init__(self, frame: QWidget, curve: tuple[float, ...]):
        super().__init__(frame)
        self._frame = frame
        x1, y1, x2, y2 = curve
        easing = QEasingCurve(QEasingCurve.Type.BezierSpline)
        easing.addCubicBezierSegment(QPointF(x1, y1), QPointF(x2, y2), QPointF(1, 1))
        self._slide = QPropertyAnimation(frame, b"geometry", self)
        self._slide.setEasingCurve(easing)
        self._slide.finished.connect(self._settle)

    def running(self) -> bool:
        return self._slide.state() == QPropertyAnimation.State.Running

    def go(self, target: QRect, duration: int) -> None:
        self.stop()
        now, layout = self._frame.geometry(), self._frame.layout()
        if duration <= 0 or self._frame.isHidden() or now == target:
            self._frame.setGeometry(target)
            return
        # Rộng ra thì trang có cỡ mới ngay từ đầu, hẹp lại thì giữ cỡ cũ tới cuối, khỏi hở chỗ trống
        layout.setGeometry(QRect(0, 0, max(now.width(), target.width()), target.height()))
        layout.setEnabled(False)
        self._slide.setDuration(duration)
        self._slide.setStartValue(now)
        self._slide.setEndValue(target)
        self._slide.start()

    def stop(self) -> None:
        if self.running():
            self._slide.stop()
            self._settle()

    def _settle(self) -> None:
        layout = self._frame.layout()
        layout.setEnabled(True)
        layout.setGeometry(self._frame.rect())


class _KeepValue(QObject):
    def eventFilter(self, _watched, event) -> bool:
        if event.type() == QEvent.Type.Wheel:
            event.ignore()  # để trang bên ngoài cuộn
            return True
        return False


def ignore_wheel(*boxes: QWidget) -> None:
    """Cuộn trang mà con trỏ đang ở trên ô chọn thì không được đổi giá trị của ô đó."""
    for box in boxes:
        box.installEventFilter(_KeepValue(box))
