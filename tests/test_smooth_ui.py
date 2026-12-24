"""Các chi tiết làm app mượt: rê chuột trên biểu đồ, dùng lại dòng, hoàn tác, phím tắt, cuộn êm."""

from datetime import datetime, timedelta

import pytest
from conftest import SITE
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QToolButton

from shuukatsu.store import Event
from shuukatsu.ui import motion
from shuukatsu.ui.dashboard import EventRow


def _event(days: int, title: str, **labels) -> Event:
    day = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
    return Event("deadline", day, "23:59", title, **labels)


@pytest.fixture
def board(window, store, wait):
    account = store.add("dummy A")
    store.add_events(
        account,
        [
            _event(3, "Nộp ES", original="ES提出締切", topic="senko"),
            _event(9, "Làm test", topic="senko"),
            _event(12, "Intern", topic="intern"),
        ],
    )
    window.show_dashboard()
    wait(lambda: len(_rows(window.dashboard)) == 3)
    return window.dashboard


def _rows(board) -> dict[str, EventRow]:
    found = [r for r in board.findChildren(EventRow) if r.isVisibleTo(board)]
    return {r.findChild(type(board.summary), "eventTitle").text(): r for r in found}


def _wheel(widget, notches: float) -> QWheelEvent:
    where = QPointF(widget.rect().center())
    event = QWheelEvent(
        where,
        widget.mapToGlobal(where),
        QPoint(),
        QPoint(0, int(notches * 120)),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(widget, event)
    return event


# --- biểu đồ ---
def test_details_show_at_once_when_pointing(board, window):
    chart = board.timeline

    def point(mark):
        QTest.mouseMove(chart, QPoint(int(mark.x + 8), int(chart._label_top(mark) + 8)))
        QApplication.processEvents()

    first, second = chart.marks[:2]
    point(first)
    assert not chart.card.isHidden() and chart.card.parentWidget() is window
    text = chart.card.text()
    assert "dummy A" in text and "Nộp ES" in text and "ES提出締切" in text and "còn 3 ngày" in text
    # Thẻ nằm dưới biểu đồ, không che việc nào, và không lọt ra ngoài cửa sổ
    assert chart.card.y() >= chart.mapTo(window, QPoint(0, chart.height())).y()
    assert window.rect().contains(chart.card.geometry())
    drawn = chart._drawn
    point(second)
    assert "Làm test" in chart.card.text() and "ES提出締切" not in chart.card.text()
    assert chart._drawn is drawn  # chỉ vẽ thêm phần đang chỉ, không vẽ lại cả biểu đồ
    chart.leave_mark()
    assert chart.card.isHidden()
    point(first)
    window.show_page("settings")
    assert chart.card.isHidden()


# --- bảng ---
def test_unchanged_rows_are_kept(board, store, wait):
    before = _rows(board)
    board.refresh()
    assert _rows(board) == before
    event = next(e for e in store.events() if e.title == "Làm test")
    before["Làm test"].status_changed.emit(event.id, "done")
    wait(lambda: store.events()[1].status == "done")
    after = _rows(board)
    assert after["Nộp ES"] is before["Nộp ES"] and after["Làm test"] is not before["Làm test"]
    order = [board._table_rows.itemAt(i).widget() for i in range(board._table_rows.count())]
    titles = {row: title for title, row in after.items()}
    assert [titles[w] for w in order if w in titles] == ["Intern", "Nộp ES", "Làm test"]


def test_labels_menu_is_filled_when_opened(board):
    row = _rows(board)["Intern"]
    menu = next(b.menu() for b in row.findChildren(QToolButton) if b.menu())
    assert menu.isEmpty()
    menu.aboutToShow.emit()
    menu.aboutToShow.emit()
    texts = [a.text() for a in menu.actions() if not a.isSeparator()]
    assert len(texts) == 7 and [a.text() for a in menu.actions() if a.isChecked()][0] == "Intern"


def test_hiding_can_be_undone(board, window, store, wait):
    event = next(e for e in store.events() if e.title == "Nộp ES")
    _rows(board)["Nộp ES"].status_changed.emit(event.id, "hidden")
    wait(lambda: "Nộp ES" not in _rows(board))
    assert window.toast.label.text() == "Đã ẩn: Nộp ES" and not window.toast.isHidden()
    window.toast.button.click()
    assert "Nộp ES" in _rows(board) and window.toast.isHidden()
    assert next(e for e in store.events() if e.id == event.id).status == "open"


# --- cuộn ---
def test_wheel_slides_and_does_not_change_settings(window, wait, monkeypatch):
    monkeypatch.setattr(motion, "animations_on", lambda: True)
    window.resize(900, 420)
    window.show_page("settings")
    QApplication.processEvents()
    page = window.settings
    bar = page.verticalScrollBar()
    assert bar.maximum() > 0
    before = page.look.currentIndex()
    assert not _wheel(page.look, -1).isAccepted() and page.look.currentIndex() == before
    bar.setValue(0)
    _wheel(page.viewport(), -1)
    assert bar.value() < min(motion.PIXELS, bar.maximum())  # trượt dần chứ không nhảy
    wait(lambda: bar.value() == min(motion.PIXELS, bar.maximum()))


# --- mở công ty ---
def test_first_web_page_does_not_rebuild_the_window(window, open_site):
    handle = window.windowHandle()
    seen = []

    class Watch(motion.QObject):
        def eventFilter(self, _watched, event):
            if event.type() in (QEvent.Type.Hide, QEvent.Type.WinIdChange):
                seen.append(event.type())
            return False

    watch = Watch()
    window.installEventFilter(watch)
    open_site(f"{SITE}/basic")
    assert seen == [] and window.windowHandle() is handle


def test_opening_page_covers_the_login(window, store, site, wait):
    from conftest import LOGIN_ID, SECRET

    from shuukatsu import vault

    account = store.add("dummy", f"{SITE}/basic", LOGIN_ID)
    vault.set_password(account, SECRET)
    said = []
    window.opening.say = said.append
    window.open_account(account)
    session = window._sessions[account]
    assert window.stack.currentWidget() is window.opening
    wait(lambda: window.stack.currentWidget() is session.view, what="hiện trang web")
    assert session.flow.logged_in and "Đang đăng nhập..." in said


def test_page_that_needs_the_user_is_shown(window, open_site, wait):
    session = open_site(f"{SITE}/captcha")
    wait(lambda: window.stack.currentWidget() is session.view)
    assert "CAPTCHA" in window.banner.label.text()


def test_ai_panel_only_beside_a_company(window, open_site):
    assert window.ai.isHidden() and window.ai_toggle.isHidden()
    open_site(f"{SITE}/basic")
    assert not window.ai.isHidden() and not window.ai_toggle.isHidden()
    window.ai_toggle.click()
    window.show_dashboard()
    assert window.ai.isHidden() and not window.ai_toggle.isChecked()


def test_column_widths_survive_the_ai_panel(window, store, open_site, monkeypatch):
    from shuukatsu.ui.main_window import MainWindow

    window.resize(1500, 800)
    open_site(f"{SITE}/basic")
    window.splitter.setSizes([260, 880, 360])
    side, _center, ai = window.splitter.sizes()
    window.show_dashboard()
    assert window.splitter.sizes()[0] == side and window.splitter.sizes()[2] == 0
    window.open_account(window.sidebar.list.item(0).data(Qt.ItemDataRole.UserRole))
    assert window.splitter.sizes()[0] == side and window.splitter.sizes()[2] == ai
    window.show_dashboard()
    window.close()
    # Màn hình giả của test chỉ rộng 800, Qt sẽ ép cửa sổ nhỏ lại
    monkeypatch.setattr(MainWindow, "restoreGeometry", lambda w, _saved: w.resize(1500, 800))
    again = MainWindow(store)
    again.show()
    QApplication.processEvents()
    assert again.splitter.sizes()[0] == side and again._ai_width == ai
    again.close()


# --- phím ---
def test_find_company_by_keyboard(window, store, wait):
    store.add("dummy A")
    second = store.add("dummy B")
    window.show_dashboard()
    window.activateWindow()
    window.sidebar.focus_search()
    QTest.keyClicks(window.sidebar.search, "b")
    QTest.keyClick(window.sidebar.search, Qt.Key.Key_Return)
    assert window._shown_id == second and window.sidebar.search.text() == ""


def test_find_in_page(window, open_site, site, wait):
    site.html["/login"] = (
        "<!DOCTYPE html><title>x</title><a href='/logout'>ログアウト</a><p>締切 A 締切 B</p>"
    )
    session = open_site(f"{SITE}/basic")
    wait(session.at_top)
    window.find_bar.open_for(session.view)
    window.find_bar.input.setText("締切")
    wait(lambda: window.find_bar.count.text().endswith("/2"))
    QTest.keyClick(window.find_bar.input, Qt.Key.Key_Escape)
    assert window.find_bar.isHidden()


def test_answer_is_read_from_its_start(window, open_site, wait):
    from shuukatsu.ui.ai_panel import Message

    session = open_site(f"{SITE}/basic")
    wait(session.at_top)
    panel, i = window.ai, session.account_id
    panel._say(i, Message("user", "câu hỏi"))
    panel._say(i, Message("ai", "\n\n".join(f"dòng dummy {n}" for n in range(200))))
    panel._say(i, Message("note", "Đã thêm 1 sự kiện vào dashboard."))
    bar = panel._scroll.verticalScrollBar()
    wait(lambda: bar.maximum() > 1000)
    wait(lambda: 0 < bar.value() < 400, what="đứng ở đầu câu trả lời")
