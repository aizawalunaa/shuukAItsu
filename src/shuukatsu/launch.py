"""Mở app khi không có console: pythonw và bản đóng gói.

Lỗi lúc nạp thư viện xảy ra trước khi app kịp vẽ gì, nên báo bằng hộp thoại của Windows. Không có nó
thì người dùng bấm đúp mà không thấy gì hiện ra.
"""

import ctypes
import sys
import traceback

ICON_ERROR = 0x10


def tell(text: str) -> None:
    ctypes.windll.user32.MessageBoxW(None, text, "shuukatsu", ICON_ERROR)


def run() -> int:
    try:
        from .__main__ import main
    except Exception as error:
        last = traceback.extract_tb(error.__traceback__)[-1]
        tell(
            "Không mở được app, có thể do thiếu thư viện.\n"
            f"{type(error).__name__}: {error}\n{last.filename}:{last.lineno}"
        )
        return 1
    if getattr(sys, "frozen", False):
        # PyInstaller chỉ chỗ tìm DLL về thư mục của app, và lệnh AI chạy từ app cũng bị theo
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    return main()


if __name__ == "__main__":
    sys.exit(run())
