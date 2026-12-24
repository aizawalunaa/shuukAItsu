"""Biểu đồ các tuần tới trên dashboard."""

import random
from datetime import datetime, timedelta

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from shuukatsu.store import Account, Event
from shuukatsu.ui.timeline import MAX_LANES, TILE, Mark, Timeline, days_shown, place

NOW = datetime(2026, 12, 23, 9, 0)


def _account(account_id: int = 1) -> Account:
    return Account(account_id, f"dummy {account_id}", "", "")


def _event(days: float, kind: str = "deadline", title: str = "Nộp ES", status="open") -> Event:
    when = NOW + timedelta(days=days)
    event = Event(kind, f"{when:%Y-%m-%d}", f"{when:%H:%M}", title)
    event.status = status
    return event


def _crossings(marks: list[Mark]) -> list[tuple[Mark, Mark]]:
    """Cặp mà vạch của việc sau đi xuyên qua, hoặc đè lên, chữ của việc trước."""
    return [
        (a, b)
        for a in marks
        for b in marks
        if a is not b and a.x <= b.x <= a.x + a.width and b.lane >= a.lane
    ]


@pytest.mark.parametrize(("width", "days"), [(200, 14), (522, 21), (748, 28), (3000, 42)])
def test_days_fill_whole_weeks(width, days):
    assert days_shown(width) == days


def test_labels_are_never_crossed():
    rng = random.Random(7)
    for _ in range(200):
        marks = []
        for _ in range(rng.randint(1, 9)):
            kind = rng.choice(("deadline", "event", "selection"))
            width = rng.uniform(40, 170)
            marks.append(Mark(_event(1, kind), _account(), rng.uniform(0, 700), "chữ", width))
        lanes = place(marks)
        assert lanes <= MAX_LANES
        assert max(m.lane for m in marks) == lanes - 1
        if lanes < MAX_LANES:
            assert _crossings(marks) == []


def test_near_deadline_keeps_its_name():
    marks = [Mark(_event(i, "event"), _account(), 40 + i * 50, "chữ", 160) for i in range(1, 9)]
    deadline = Mark(_event(0), _account(), 40, "Nộp ES", 160)
    assert place([*marks, deadline]) <= MAX_LANES
    assert deadline.text == "Nộp ES"
    assert any(not m.text and m.width == TILE for m in marks)


def test_shows_only_what_is_still_ahead(qapp):
    chart = Timeline()
    chart.resize(700, 100)
    events = [
        _event(-1),
        _event(2),
        _event(3, status="done"),
        _event(4, status="hidden"),
        _event(300),
    ]
    chart.show_events([(event, _account()) for event in events], NOW)
    assert [m.event for m in chart.marks] == [events[1]]


def test_click_opens_the_company(qapp):
    chart = Timeline()
    chart.resize(700, 100)
    chart.show_events([(_event(2), _account(5)), (_event(9), _account(6))], NOW)
    opened = []
    chart.open_account.connect(opened.append)
    mark = chart.marks[1]
    middle = QPoint(int(mark.x + 8), int(chart._label_top(mark) + 8))
    QTest.mouseClick(chart, Qt.MouseButton.LeftButton, pos=middle)
    QTest.mouseClick(chart, Qt.MouseButton.LeftButton, pos=QPoint(690, 2))
    assert opened == [6]
    assert not chart.grab().isNull()
