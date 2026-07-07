"""System utilities."""
from __future__ import annotations

import socket
import platform
from typing import Tuple

import psutil


def get_computer_name() -> str:
    try:
        return socket.gethostname()
    except Exception:
        return platform.node()


def get_cpu_ram() -> Tuple[float, float]:
    """Return CPU percent and RAM percent."""
    try:
        cpu = psutil.cpu_percent(interval=0.1)
        ram = psutil.virtual_memory().percent
        return cpu, ram
    except Exception:
        return 0.0, 0.0
