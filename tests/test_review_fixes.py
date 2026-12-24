"""Hai lỗi tìm thấy khi rà code: lọc sau khi cắt, và quên menu cố định khi bộ nhớ đầy."""

import pytest

from shuukatsu import news, prompt, store
from shuukatsu.ai import Page


@pytest.mark.parametrize("kept", range(1, 12))
def test_login_id_at_the_cut_is_not_half_sent(kept):
    login_id = "dummy-abc-77"
    """Lọc trước rồi mới cắt. Chỗ cắt lệch từng chữ, ở cả hai nửa còn giữ lại."""
    text = "a" * kept + f"{login_id} " * (prompt.MAX_BYTES // 8)
    sent = prompt.build_summary("会社", [Page("t", "https://example.jp/", text)], [login_id])
    assert "app đã cắt" in sent and "dummy" not in sent and "abc-77" not in sent


def test_fixed_menu_is_not_news_when_memory_is_full(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "MAX_KNOWN", 6)
    db = store.Store(tmp_path / "a.db")
    account = db.add("dummy")
    menu = "ホーム\nメッセージ\n設定\n"
    db.record_top_page(account, menu)
    for i in range(10):
        assert db.record_top_page(account, f"{menu}お知らせ{'abcdefghij'[i]}") == [
            f"お知らせ{'abcdefghij'[i]}"
        ]
    assert news.MAX_KNOWN > 6
    db.close()
