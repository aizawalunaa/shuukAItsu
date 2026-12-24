"""Mang dữ liệu giữa hai máy mà không ghép nhầm mật khẩu.

Mật khẩu trong Credential Manager và cookie trong profiles/ gắn với số thứ tự công ty. Số 3 ở máy
này và số 3 ở máy kia có thể là hai công ty khác nhau, nên công ty nào không chắc là của máy này thì
nhận số mới, và người dùng nhập lại mật khẩu.
"""

import getpass
import hashlib
import platform
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from . import vault
from .store import Account, Store

SETTING = "machine"


def this_machine() -> str:
    """Dấu riêng của máy và user Windows này. Đã băm nên không đọc ngược ra được gì."""
    try:
        import winreg

        path = r"SOFTWARE\Microsoft\Cryptography"
        access = winreg.KEY_READ | winreg.KEY_WOW64_64KEY
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path, 0, access) as key:
            name = str(winreg.QueryValueEx(key, "MachineGuid")[0])
    except (ImportError, OSError):
        name = platform.node()
    try:
        user = getpass.getuser()
    except OSError:  # thiếu biến USERNAME. Thư mục người dùng cũng riêng cho từng user
        user = Path.home().name
    return hashlib.sha256(f"{name}|{user}".encode()).hexdigest()[:16]


def has_password(account_id: int) -> bool:
    """Không đọc được thì coi như có: thà bắt nhập lại còn hơn ghép nhầm."""
    try:
        return vault.get_password(account_id) is not None
    except Exception:
        return True


def missing(store: Store) -> list[Account]:
    """Các công ty có ID mà máy này chưa có mật khẩu. Credential Manager hỏng thì ném lỗi."""
    return [
        a
        for a in store.accounts()
        if a.login_id and not a.registering and vault.get_password(a.id) is None
    ]


def _same(one: Account, other: Account) -> bool:
    return (
        urlsplit(one.url).hostname == urlsplit(other.url).hostname
        and one.login_id == other.login_id
        and bool(one.login_id or one.name == other.name)
    )


def plan(
    coming: list[Account],
    here: list[Account],
    foreign: bool,
    taken: Callable[[int], bool],
    free: int,
) -> dict[int, int]:
    """Số cũ -> số mới cho mọi công ty của file sắp nhập. free: số đầu tiên chưa ai dùng."""
    found: dict[int, int] = {}
    left = {a.id: a for a in here}
    # Trùng cả số thì xét trước, để công ty giống hệt ở số khác không giành mất
    for same_number in (True, False):
        for account in coming:
            if account.id in found:
                continue
            for old in left.values():
                if (old.id == account.id or not same_number) and _same(old, account):
                    found[account.id] = old.id
                    del left[old.id]
                    break
    known, used = {a.id for a in here}, set(found.values())
    for account in coming:
        if account.id in found:
            continue
        if foreign or account.id in known | used or taken(account.id):
            found[account.id] = free
            free += 1
        else:
            found[account.id] = account.id
    return found


def restore(store: Store, path: Path) -> None:
    """Thay dữ liệu bằng file đã chọn, của máy này hoặc của máy khác."""
    mine = this_machine()

    def renumber(coming: list[Account], here: list[Account], marker: str, free: int):
        if marker == mine:
            return {}
        # Không có dấu: file của bản app cũ. Đa số là của chính máy này, nên chỉ đổi số khi vướng
        return plan(coming, here, bool(marker), has_password, free)

    store.restore_from(path, renumber)
    store.set_setting(SETTING, mine)


def settle(store: Store) -> None:
    """Gọi khi mở app. Thư mục dữ liệu chép tay từ máy khác sang: số nào đã có mật khẩu ở máy này
    thì đó là mật khẩu của một công ty khác."""
    mine, marker = this_machine(), store.get_setting(SETTING)
    if marker == mine:
        return
    if marker:
        taken = [a.id for a in store.accounts() if has_password(a.id)]
        store.renumber({old: store.last_id() + n for n, old in enumerate(taken, 1)})
        store.set_setting("setup", "open")  # mật khẩu không đi theo, trang đầu liệt kê chỗ thiếu
    store.set_setting(SETTING, mine)
