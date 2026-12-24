"""Điểm vào của bản đóng gói. PyInstaller cần một file script, không nhận `-m`."""

import sys

from shuukatsu.launch import run

sys.exit(run())
