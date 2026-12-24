"""Dọn cache và khung trang cũ. Cookie thì không bao giờ được đụng tới."""

import os
import time

import pytest
from conftest import SITE

from shuukatsu import tidy
from shuukatsu.paths import data_dir, profile_dir


@pytest.fixture
def profile(data):
    def profile(account_id, size):
        folder = profile_dir(account_id)
        for name in tidy.CACHES:
            (folder / name / "sub").mkdir(parents=True)
            (folder / name / "sub" / "f_1").write_bytes(b"x" * (size // len(tidy.CACHES)))
        (folder / "Cookies").write_text("dummy", encoding="utf-8")
        (folder / "Local Storage").mkdir()
        (folder / "Local Storage" / "f").write_text("dummy", encoding="utf-8")
        return folder

    return profile


def left(folder):
    return sorted(p.name for p in folder.iterdir())


KEPT = ["Cookies", "Local Storage"]


def test_only_a_cache_over_the_limit_is_dropped(profile):
    small, big = profile(1, tidy.MB // 2), profile(2, 2 * tidy.MB)
    assert tidy.cache_size() == tidy.MB // 2 + 2 * tidy.MB
    assert not tidy.trim_cache(1, 1) and tidy.trim_cache(2, 1)
    assert left(small) == sorted([*KEPT, *tidy.CACHES]) and left(big) == KEPT
    assert not tidy.trim_cache(3, 1)  # công ty chưa mở lần nào


def test_opened_companies_and_other_folders_are_left_alone(profile):
    opened, closed = profile(1, 400), profile(2, 400)
    other = data_dir() / "profiles" / "khac" / "cache"
    other.mkdir(parents=True)
    tidy.drop_caches({1})
    assert "cache" in left(opened) and left(closed) == KEPT and other.exists()


def test_old_scans_go(data):
    folder = data_dir() / "scan"
    folder.mkdir()
    for name, days in (("1-top.html", 1), ("1-form-1.html", 100), ("ghi-chu.txt", 100)):
        path = folder / name
        path.write_text("dummy", encoding="utf-8")
        os.utime(path, (time.time() - days * 86400,) * 2)
    assert tidy.drop_old_scans(0) == 0
    assert tidy.drop_old_scans(90) == 1
    assert left(folder) == ["1-top.html", "ghi-chu.txt"]


def test_window_uses_the_limit_and_can_clear(window, open_site, store, wait, profile):
    """Mở công ty lần đầu trong phiên thì cache quá mức bị xóa, trang vẫn mở được."""
    store.set_setting("cache_mb", "10")
    next_id = store.add("dummy", "") + 1
    folder = profile(next_id, 11 * tidy.MB)
    session = open_site(f"{SITE}/basic")
    assert session.account_id == next_id
    wait(session.at_top)
    assert not (folder / "cache" / "sub").exists() and (folder / "Local Storage").exists()
    window._clear_cache()  # công ty đang mở: trình duyệt tự dọn, trang vẫn sống
    assert not session.closed
