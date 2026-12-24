"""Bài thử cho AI: đọc một thư bịa, xem có ra đúng hạn không.

Không có dữ liệu nào của người dùng. Model yếu vẫn trả lời "OK" được, nhưng đọc sót hạn.
"""

from . import digest
from .ai import Page
from .prompt import Prompt, build_summary

_MAIL = """冬のインターンシップにご応募いただく皆様へ
下記の2点をお済ませください。
・エントリーシートの提出締切：2099年1月21日 23:59
・適性検査（SPI）の受検期限：2099年1月26日 正午
なお、2099年2月1日は会社の休業日です。"""
_WANTED = {("2099-01-21", "23:59"), ("2099-01-26", "12:00")}


def question() -> Prompt:
    page = Page("インターンシップのご案内", "", _MAIL, "thu", "2098/12/20", "trial")
    return build_summary("株式会社サンプル", [page], [])


def passed(raw: str) -> bool:
    found = digest.read_summary(raw)
    rows = [e for e in found["su_kien"] if isinstance(e, dict)] if found else []
    return {(e.get("ngay"), e.get("gio")) for e in rows} == _WANTED
