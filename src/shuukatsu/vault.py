"""Mật khẩu trong Windows Credential Manager. Nơi duy nhất của app được đụng tới keyring."""

import keyring
import keyring.errors

SERVICE = "shuukatsu-mypage"


def _key(account_id: int) -> str:
    return f"account-{account_id}"


def set_password(account_id: int, password: str) -> None:
    keyring.set_password(SERVICE, _key(account_id), password)


def get_password(account_id: int) -> str | None:
    return keyring.get_password(SERVICE, _key(account_id))


def delete_password(account_id: int) -> None:
    try:
        keyring.delete_password(SERVICE, _key(account_id))
    except keyring.errors.PasswordDeleteError:
        pass  # chưa từng lưu


# --- API key của AI ---
def set_ai_key(host: str, key: str) -> None:
    """Mỗi dịch vụ một key, để đổi địa chỉ thì key cũ không bị gửi sang nơi mới."""
    keyring.set_password(SERVICE, f"ai-{host}", key)


def get_ai_key(host: str) -> str | None:
    return keyring.get_password(SERVICE, f"ai-{host}")


def delete_ai_key(host: str) -> None:
    try:
        keyring.delete_password(SERVICE, f"ai-{host}")
    except keyring.errors.PasswordDeleteError:
        pass
