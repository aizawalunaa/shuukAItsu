"""AI gọi bằng API key, theo kiểu Chat Completions của OpenAI.

Rất nhiều hãng nhận cùng kiểu này, nên thêm một AI chỉ là đổi địa chỉ, key và tên model. Không gửi
công cụ nào kèm theo: AI chỉ đọc chữ và trả lời.
"""

import json
import re
from collections.abc import Callable
from urllib.parse import urlsplit

from .ai import MODEL_NAME, AIError, Flaky, Runner

# Tên -> địa chỉ. Chỉ để điền sẵn, địa chỉ nào khác cũng được
SERVICES = {
    "OpenAI": "https://api.openai.com/v1",
    "Gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "DeepSeek": "https://api.deepseek.com",
    "OpenRouter": "https://openrouter.ai/api/v1",
    "Ollama": "http://localhost:11434/v1",
    "LM Studio": "http://localhost:1234/v1",
}
_LOCAL = ("localhost", "127.0.0.1", "::1")
# Có hãng không nhận schema: lùi dần, và nhớ lại để lần sau khỏi hỏi thừa
_SHAPES = ("json_schema", "json_object", "")
_shape_of: dict[tuple[str, str], int] = {}
_AS_JSON = "Trả lời bằng đúng một JSON theo schema này, không thêm chữ nào khác:"
# Chữ Nhật, chữ Việt khoảng 2-4 byte một token. Ít token hơn hẳn mức này là AI đã bị cắt mất trang
_BYTES_PER_TOKEN, _WORTH_CHECKING = 6, 4000


class _Refused(AIError):
    """Server không nhận câu gửi, có thể vì không hiểu response_format."""


def clean_address(text: str) -> str:
    """Địa chỉ gốc để ghép /chat/completions. Trống nếu không dùng được.

    http chỉ cho AI chạy ngay trên máy: đi ra mạng thì key và chữ trong mypage bị lộ.
    """
    address = re.sub(r"/+(chat/completions/*)?$", "", text.strip())
    try:
        parts = urlsplit(address)
        port_ok = parts.port is None or parts.port > 0
    except ValueError:
        return ""
    if not parts.hostname or not port_ok or parts.username or parts.query or parts.fragment:
        return ""
    if not address.isascii() or re.search(r"\s", address):
        return ""
    safe = parts.scheme == "https" or (parts.scheme == "http" and is_local(address))
    return address if safe else ""


def is_local(address: str) -> bool:
    return urlsplit(address).hostname in _LOCAL


def host(address: str) -> str:
    """Tên để hiện, và để cất key: key của dịch vụ này không bao giờ gửi sang dịch vụ khác."""
    return urlsplit(address).netloc.lower()


class Api:
    def __init__(self, address: str, model: str, key: Callable[[], str | None]):
        self.address, self.model, self._key = clean_address(address), model, key

    @property
    def label(self) -> str:
        return f"API ({host(self.address)})" if self.address else "API key"

    def ask(self, prompt: str, runner: Runner) -> str:
        if not self.address or not self.model:
            raise AIError("Chưa nối AI bằng API key. Mở Cài đặt để nối.")
        if not getattr(prompt, "schema", ""):
            return self._talk([{"role": "user", "content": str(prompt)}], {}, runner)
        place = (self.address, self.model)
        n = _shape_of.get(place, 0)
        while True:
            try:
                text = self._talk(*self._shaped(prompt, _SHAPES[n]), runner)
            except _Refused:
                n += 1
                if n == len(_SHAPES):
                    raise
            else:
                _shape_of[place] = n
                return _bare(text)

    @staticmethod
    def _shaped(prompt, shape: str) -> tuple[list[dict], dict]:
        schema, system = json.loads(prompt.schema), prompt.rules
        extra = {"response_format": {"type": shape}} if shape else {}
        if shape == "json_schema":
            extra["response_format"][shape] = {"name": "reply", "strict": True, "schema": schema}
        else:
            system = f"{system}\n\n{_AS_JSON}\n{json.dumps(schema, ensure_ascii=False)}"
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt.data},
        ]
        return messages, extra

    def _talk(self, messages: list[dict], extra: dict, runner: Runner) -> str:
        body = {"model": self.model, "messages": messages} | extra
        data = self._call("POST", "/chat/completions", runner, body)
        try:
            choice = data["choices"][0]
            text, end = choice["message"].get("content"), choice.get("finish_reason")
        except (KeyError, IndexError, TypeError, AttributeError):
            raise Flaky("API trả về kết quả không đọc được.") from None
        if end == "length":
            raise AIError("Câu trả lời của AI bị cắt giữa chừng vì quá dài.")
        if not isinstance(text, str) or not text.strip():
            raise Flaky("AI trả về câu trả lời trống.")
        size = sum(len(m["content"].encode()) for m in messages)
        usage = data.get("usage")
        read = usage.get("prompt_tokens") if isinstance(usage, dict) else None
        if size > _WORTH_CHECKING and type(read) is int and 0 < read * _BYTES_PER_TOKEN < size:
            raise AIError(
                "AI này chỉ nhận được một phần trang nên có thể sót hạn, "
                "hãy tăng độ dài ngữ cảnh (context) của model."
            )
        return text.strip()

    def models(self, runner: Runner) -> list[str]:
        data = self._call("GET", "/models", runner)
        rows = data.get("data") if isinstance(data, dict) else None
        names = [row.get("id") for row in rows or [] if isinstance(row, dict)]
        return sorted(n for n in names if isinstance(n, str) and MODEL_NAME.fullmatch(n))

    def _call(self, method: str, path: str, runner: Runner, body: dict | None = None):
        key = (self._key() or "").strip()
        if not key and not is_local(self.address):
            raise AIError("Chưa có API key. Mở Cài đặt để nhập.")
        headers = {"Accept": "application/json", "User-Agent": "shuukatsu"}
        if key:
            if not (key.isascii() and key.isprintable()):
                raise AIError("API key có ký tự lạ. Mở Cài đặt để nhập lại.")
            headers["Authorization"] = f"Bearer {key}"
        raw = b""
        if body is not None:
            headers["Content-Type"] = "application/json"
            raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        status, answer = runner.fetch(method, self.address + path, headers, raw)
        try:
            data = json.loads(answer)
        except ValueError:
            data = None
        if status != 200 or data is None:
            raise _complaint(status, data, key)
        return data


def _complaint(status: int, data: object, key: str) -> AIError:
    """Lỗi để báo. Có hãng chép lại key vào lời báo lỗi, nên 401 thì không đưa lời đó ra."""
    if status in (401, 403):
        return AIError(f"API key không đúng hoặc không có quyền (mã {status}).")
    if status == 402:
        return AIError("Tài khoản API đã hết tiền.")
    if status == 429:
        return AIError("Hết lượt dùng AI, chờ một lúc rồi thử lại.")
    if status == 200:
        return Flaky("API trả về kết quả không đọc được.")
    if isinstance(data, list) and data:  # Gemini gói lời báo lỗi trong một danh sách
        data = data[0]
    error = data.get("error", data) if isinstance(data, dict) else ""
    detail = str(error.get("message") or "") if isinstance(error, dict) else str(error or "")
    if key:
        detail = detail.replace(key, "***")
    detail = " ".join(detail.split())[:200] or "không nói lý do"
    if status == 400 and re.search(r"api.?key", detail, re.I):  # Gemini không dùng mã 401
        return AIError("API key không đúng hoặc không có quyền (mã 400).")
    if status == 404:
        return AIError(f"Không có model hoặc địa chỉ này (mã 404): {detail}")
    kind = Flaky if status >= 500 else _Refused if status in (400, 422) else AIError
    return kind(f"API báo lỗi (mã {status}): {detail}")


def _bare(text: str) -> str:
    """Model không theo schema hay bọc JSON trong ``` và viết phần suy nghĩ ở trước."""
    text = re.sub(r"^\s*<think>.*?</think>\s*", "", text, flags=re.S)
    fenced = re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", text, re.S)
    return fenced[1] if fenced else text
