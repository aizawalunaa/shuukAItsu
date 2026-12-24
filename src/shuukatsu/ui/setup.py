"""Ba bước chuẩn bị ở máy mới: danh sách công ty, mật khẩu, AI. Chỉ gửi số và tên công ty cho vỏ."""

from .. import ai, moving
from ..store import Store

SETTING = "setup"  # open: đang làm dở, done: người dùng đã bấm Xong. Trống: dùng app từ trước


def snapshot(store: Store, note: tuple[str, str], testing: bool) -> dict | None:
    """None: không cần hiện. note: kết quả lần Thử AI gần nhất và loại của nó."""
    accounts = store.accounts()
    if not accounts and store.get_setting(SETTING) != "open":
        store.set_setting(SETTING, "open")
    if store.get_setting(SETTING) != "open":
        return None
    problem, missing = "", []
    try:
        missing = [{"id": a.id, "name": a.name} for a in moving.missing(store)]
    except Exception as error:  # Credential Manager bị chính sách của máy chặn
        problem = type(error).__name__
    provider = store.get_setting("ai_provider", ai.DEFAULT_PROVIDER)
    return {
        "companies": len(accounts),
        "missing": missing,
        "problem": problem,
        "ai": ai.PROVIDERS.get(provider, ""),
        "note": {"text": note[0], "tone": note[1]},
        "testing": testing,
    }
