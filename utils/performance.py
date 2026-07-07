"""Performance monitoring and optimization utilities."""
from __future__ import annotations

import psutil
from typing import Tuple


class PerformanceMonitor:
    """Track and report performance metrics."""

    def __init__(self) -> None:
        self.last_cpu = 0.0
        self.last_ram = 0.0
        self.peak_cpu = 0.0
        self.peak_ram = 0.0

    def update(self) -> Tuple[float, float]:
        """Get current CPU and RAM usage, update peaks."""
        try:
            cpu = psutil.cpu_percent(interval=0.01)
            ram = psutil.virtual_memory().percent
            self.last_cpu = cpu
            self.last_ram = ram
            if cpu > self.peak_cpu:
                self.peak_cpu = cpu
            if ram > self.peak_ram:
                self.peak_ram = ram
            return cpu, ram
        except Exception:
            return 0.0, 0.0

    def get_peak(self) -> Tuple[float, float]:
        """Return peak CPU and RAM usage seen."""
        return self.peak_cpu, self.peak_ram

    def reset_peaks(self) -> None:
        """Reset peak counters."""
        self.peak_cpu = self.last_cpu
        self.peak_ram = self.last_ram


def get_process_memory_mb() -> float:
    """Get current process memory usage in MB."""
    try:
        proc = psutil.Process()
        return proc.memory_info().rss / (1024 * 1024)
    except Exception:
        return 0.0
