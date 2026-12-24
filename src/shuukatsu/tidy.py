"""Dọn những thứ tự phình ra: cache của trình duyệt và khung trang lưu để sửa lỗi.

Chỉ xóa những thư mục cache có tên trong CACHES. Cookie nằm cạnh đó, không được đụng tới.
"""

import shutil
import time
from pathlib import Path

from .paths import data_dir, profile_dir

CACHES = ("cache", "GPUCache", "DawnGraphiteCache", "DawnWebGPUCache")  # mất thì tự tạo lại
CACHE_MB = (10, 30, 100)  # giới hạn cho mỗi công ty
SCAN_DAYS = (30, 90, 365, 0)  # 0 là không tự xóa
USUAL_CACHE_MB, USUAL_SCAN_DAYS = 30, 90
MB = 1024 * 1024


def _size(folder: Path) -> int:
    total = 0
    for name in CACHES:
        for path in (folder / name).rglob("*"):
            try:
                total += path.stat().st_size if path.is_file() else 0
            except OSError:  # trình duyệt vừa xóa
                continue
    return total


def _profiles() -> list[Path]:
    return [p for p in (data_dir() / "profiles").glob("*") if p.name.isdigit()]


def cache_size() -> int:
    """Số byte cache của mọi công ty."""
    return sum(map(_size, _profiles()))


def _drop(folder: Path) -> None:
    for name in CACHES:
        shutil.rmtree(folder / name, ignore_errors=True)


def trim_cache(account_id: int, limit_mb: int) -> bool:
    """Gọi trước khi tạo profile: trình duyệt đang mở thì file bị khóa.

    QWebEngineProfile.setHttpCacheMaximumSize không có tác dụng (thử ở Qt 6.12.1).
    """
    folder = profile_dir(account_id)
    if _size(folder) <= limit_mb * MB:
        return False
    _drop(folder)
    return True


def drop_caches(opened: set[int]) -> None:
    """Trừ các công ty đã mở trong phiên này, trình duyệt phải tự dọn phần đó."""
    for folder in _profiles():
        if int(folder.name) not in opened:
            _drop(folder)


def drop_old_scans(days: int) -> int:
    """Xóa khung trang và mẫu form cũ hơn chừng này ngày. Trả về số file đã xóa."""
    if days <= 0:
        return 0
    oldest, gone = time.time() - days * 86400, 0
    for path in (data_dir() / "scan").glob("*.html"):
        try:
            if path.stat().st_mtime < oldest:
                path.unlink()
                gone += 1
        except OSError:
            continue
    return gone
