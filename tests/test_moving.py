"""Mang dữ liệu sang máy khác: không công ty nào được nhận mật khẩu của công ty khác."""

import pytest
from conftest import SECRET

from shuukatsu import backup, moving, vault
from shuukatsu.store import Event, Store
from shuukatsu.ui import setup

A, B, C = (f"https://{name}.example.jp/" for name in "abc")
OTHER = "dummy-may-khac"


@pytest.fixture
def old_machine(tmp_path, monkeypatch):
    """File xuất từ máy kia: công ty a, b, c mang số 1, 2, 3."""

    def make(marker=OTHER):
        path = tmp_path / "old" / "x.db"
        path.parent.mkdir(exist_ok=True)
        store = Store(path)
        for name, url in (("a", A), ("b", B), ("c", C)):
            number = store.add(name, url, f"dummy-{name}")
            store.add_events(number, [Event("deadline", "2099-01-31", "", f"việc của {name}")])
            store.add_summary(number, "trang", "AI giả", f"tóm tắt {name}")
        store.set_setting("view_hidden", "2 3")
        store.set_setting("profiles_to_delete", "1 9")
        if marker:
            store.set_setting(moving.SETTING, marker)
        store.close()
        return path

    return make


def numbers(store):
    return {a.name: a.id for a in store.accounts()}


def whole(store):
    """Mỗi công ty còn đúng sự kiện và bản tóm tắt của mình."""
    for name, number in numbers(store).items():
        assert [e.title for e in store.events(number)] == [f"việc của {name}"]
        assert [s.text for s in store.summaries(number)] == [f"tóm tắt {name}"]
    return True


def test_other_machine_never_gets_a_wrong_password(store, old_machine):
    """Ở máy này số 1 là công ty khác, số 2 chính là công ty a."""
    store.add("khác", "https://khac.example.jp/", "dummy-khac")
    store.add("a", A, "dummy-a")
    vault.set_password(1, "dummy-cua-khac")
    vault.set_password(2, "dummy-cua-a")
    store.set_setting("profiles_to_delete", "7")
    moving.restore(store, old_machine())

    found = numbers(store)
    assert found["a"] == 2 and vault.get_password(found["a"]) == "dummy-cua-a"
    assert min(found["b"], found["c"]) > 3
    assert [a.name for a in moving.missing(store)] == ["b", "c"]
    assert whole(store)
    assert set(store.get_setting("view_hidden").split()) == {str(found["b"]), str(found["c"])}
    assert store.get_setting("profiles_to_delete") == "7"  # danh sách của máy kia bị bỏ
    assert store.add("mới") > max(found.values())
    assert store.get_setting(moving.SETTING) == moving.this_machine()


def test_empty_machine(store, old_machine):
    moving.restore(store, old_machine())
    assert whole(store) and len(moving.missing(store)) == 3


def test_own_backup_keeps_every_number(store, tmp_path):
    moving.settle(store)
    number = store.add("a", A, "dummy-a")
    vault.set_password(number, SECRET)
    copy = tmp_path / "copy.db"
    backup.copy(store.path, copy)
    store.update(number, login_id="dummy-moi")
    moving.restore(store, copy)
    assert numbers(store) == {"a": number} and moving.missing(store) == []


def test_file_without_a_mark(store, old_machine):
    """File của bản app cũ: giữ số khi không vướng gì, đổi khi số đó thuộc công ty khác."""
    store.add("khác", "https://khac.example.jp/", "dummy-khac")
    vault.set_password(3, "dummy-cua-cong-ty-da-mat")
    moving.restore(store, old_machine(marker=""))
    found = numbers(store)
    assert found["b"] == 2 and found["a"] > 3 and found["c"] > 3
    assert len(moving.missing(store)) == 3 and whole(store)


def test_folder_copied_by_hand(old_machine):
    vault.set_password(2, "dummy-cua-may-nay")
    store = Store(old_machine())
    moving.settle(store)
    found = numbers(store)
    assert found["a"] == 1 and found["c"] == 3 and found["b"] > 3
    assert len(moving.missing(store)) == 3 and whole(store)
    assert store.get_setting("setup") == "open"
    moving.settle(store)  # lần mở sau không đổi gì nữa
    assert numbers(store) == found
    store.close()


def test_first_run_after_upgrade_changes_nothing(store):
    number = store.add("a", A, "dummy-a")
    vault.set_password(number, SECRET)
    moving.settle(store)
    assert numbers(store) == {"a": number} and moving.missing(store) == []
    assert setup.snapshot(store, ("", ""), False) is None  # không hiện màn hình chuẩn bị


def test_no_user_name_in_the_environment(monkeypatch):
    for name in ("LOGNAME", "USER", "LNAME", "USERNAME"):
        monkeypatch.delenv(name, raising=False)
    assert len(moving.this_machine()) == 16


def test_unreadable_vault_counts_as_taken(monkeypatch):
    monkeypatch.setattr(vault, "get_password", lambda _id: 1 / 0)
    assert moving.has_password(1)


def test_swapped_numbers(store):
    first, second = store.add("a", A), store.add("b", B)
    store.add_summary(first, "trang", "AI giả", "của a")
    store.renumber({first: second, second: first})
    assert numbers(store) == {"a": second, "b": first}
    assert [s.text for s in store.summaries(second)] == ["của a"]


def test_setup_steps(store, monkeypatch):
    state = setup.snapshot(store, ("", ""), False)
    assert state["companies"] == 0 and state["missing"] == []
    number = store.add("a", A, "dummy-a")
    state = setup.snapshot(store, ("ổn", "good"), True)
    assert state["missing"] == [{"id": number, "name": "a"}] and state["testing"]
    assert "dummy-a" not in str(state)  # không đưa login ID cho vỏ
    monkeypatch.setattr(vault, "get_password", lambda _id: 1 / 0)
    assert setup.snapshot(store, ("", ""), False)["problem"] == "ZeroDivisionError"
    store.set_setting("setup", "done")
    assert setup.snapshot(store, ("", ""), False) is None
