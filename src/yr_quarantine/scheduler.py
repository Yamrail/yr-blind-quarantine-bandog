#!/usr/bin/env python3
"""
YamRail Blind Quarantine — Idle-Aware & CPU-Polite Background Scheduler (Draft v0.3.3)
Python 3.11+ stdlib only (ctypes Win32 API: user32.GetLastInputInfo, kernel32.GetSystemTimes).
Zero external dependencies. Strictly blind reason codes.
"""

from __future__ import annotations

import ctypes
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Optional, Tuple

if sys.platform == "win32":
    from ctypes import wintypes

    class _LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    class _FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

    _user32 = ctypes.windll.user32
    _kernel32 = ctypes.windll.kernel32
    _kernel32.GetTickCount64.restype = ctypes.c_ulonglong


def _filetime_to_int(ft: Any) -> int:  # type: ignore[name-defined]
    return (int(ft.dwHighDateTime) << 32) | int(ft.dwLowDateTime)


def compute_win32_idle_elapsed_sec(tick64: int, last_input_dwtime: int) -> float:
    """Compute elapsed idle seconds handling 32-bit DWORD GetLastInputInfo wraparound (~49.7 days)."""
    tick32 = int(tick64) & 0xFFFFFFFF
    elapsed_ms = (tick32 - (int(last_input_dwtime) & 0xFFFFFFFF)) & 0xFFFFFFFF
    # Guard: values above 0x7FFFFFFF ms (~24.8 days) are treated as ambiguous and fail closed (0.0 idle => Stage 2 deferred)
    if elapsed_ms > 0x7FFFFFFF:
        return 0.0
    return elapsed_ms / 1000.0


def read_win32_idle_seconds() -> float:
    """Return seconds elapsed since last mouse/keyboard input via user32.GetLastInputInfo."""
    if sys.platform != "win32":
        return 0.0
    lii = _LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(_LASTINPUTINFO)
    if not _user32.GetLastInputInfo(ctypes.byref(lii)):
        return 0.0
    tick64 = _kernel32.GetTickCount64()
    return compute_win32_idle_elapsed_sec(int(tick64), int(lii.dwTime))


def read_win32_system_times() -> Tuple[int, int, int]:
    """Return (idle_100ns, kernel_100ns, user_100ns) via kernel32.GetSystemTimes."""
    if sys.platform != "win32":
        return (0, 0, 0)
    idle_ft = _FILETIME()
    kernel_ft = _FILETIME()
    user_ft = _FILETIME()
    if not _kernel32.GetSystemTimes(ctypes.byref(idle_ft), ctypes.byref(kernel_ft), ctypes.byref(user_ft)):
        return (0, 0, 0)
    return (_filetime_to_int(idle_ft), _filetime_to_int(kernel_ft), _filetime_to_int(user_ft))


def compute_cpu_busy_pct(t0: Tuple[int, int, int], t1: Tuple[int, int, int]) -> float:
    """Compute system-wide CPU busy percentage between two GetSystemTimes snapshots."""
    d_idle = max(0, t1[0] - t0[0])
    d_kernel = max(0, t1[1] - t0[1])
    d_user = max(0, t1[2] - t0[2])
    # On Windows, kernel time includes idle time
    d_total = d_kernel + d_user
    if d_total <= 0:
        return 0.0
    busy = max(0.0, min(100.0, (1.0 - (d_idle / d_total)) * 100.0))
    return round(busy, 2)


@dataclass(frozen=True)
class IdlePolicy:
    min_idle_seconds: float = 180.0
    max_cpu_busy_pct: float = 35.0
    quiet_hours: Optional[Tuple[int, int]] = None  # e.g. (20, 7) -> 20:00..07:00
    poll_interval_sec: float = 2.0
    preempt_on_user_active: bool = True
    preempt_idle_threshold_sec: float = 5.0
    stage2_cooldown_sec: float = 2.0


class SystemActivityMonitor:
    """
    Monitors user idle time and system CPU busy percentage with injectable providers for testing.
    Emits strictly fixed-vocabulary blind reason codes.
    """

    def __init__(
        self,
        policy: Optional[IdlePolicy] = None,
        *,
        idle_provider: Optional[Callable[[], float]] = None,
        cpu_provider: Optional[Callable[[], float]] = None,
        clock_provider: Optional[Callable[[], datetime]] = None,
    ) -> None:
        self.policy = policy or IdlePolicy()
        self._idle_provider = idle_provider
        self._cpu_provider = cpu_provider
        self._clock_provider = clock_provider
        self._last_sys_times: Optional[Tuple[int, int, int]] = None

    def get_idle_seconds(self) -> float:
        if self._idle_provider is not None:
            return float(self._idle_provider())
        return read_win32_idle_seconds()

    def get_cpu_busy_pct(self, sample_window_sec: float = 0.12) -> float:
        if self._cpu_provider is not None:
            return float(self._cpu_provider())
        if self._last_sys_times is None:
            t0 = read_win32_system_times()
            time.sleep(sample_window_sec)
            t1 = read_win32_system_times()
            self._last_sys_times = t1
        else:
            t0 = self._last_sys_times
            t1 = read_win32_system_times()
            self._last_sys_times = t1
        if (t1[1] + t1[2]) - (t0[1] + t0[2]) <= 0:
            return 100.0  # F-21: CPU load unknown (API failure / non-Windows / zero delta) -> fail closed (defer)
        return compute_cpu_busy_pct(t0, t1)

    def is_quiet_hours(self) -> bool:
        if self.policy.quiet_hours is None:
            return False
        start_v, end_v = self.policy.quiet_hours
        now = self._clock_provider() if self._clock_provider is not None else datetime.now()
        # M3 fix: support both legacy (hour, hour) <=24 and minute-precision (start_min, end_min)
        if max(start_v, end_v) <= 24:
            start_m, end_m = start_v * 60, end_v * 60
        else:
            start_m, end_m = start_v, end_v
        if start_m == end_m:
            return False  # Equal start/end is empty window, NEVER 24/7 bypass
        cur_m = now.hour * 60 + now.minute
        if start_m < end_m:
            return start_m <= cur_m < end_m
        # Overnight wrap (e.g. 20:00..07:00)
        return cur_m >= start_m or cur_m < end_m

    def can_run_stage2(self) -> Tuple[bool, str]:
        """
        Return (allowed, blind_reason_code).
        Allowed when:
          - Inside quiet_hours AND cpu_busy_pct <= max_cpu_busy_pct, OR
          - idle_seconds >= min_idle_seconds AND cpu_busy_pct <= max_cpu_busy_pct.
        """
        cpu_pct = self.get_cpu_busy_pct()
        if cpu_pct > self.policy.max_cpu_busy_pct:
            return False, "DEFER_HIGH_CPU_BUSY"

        idle_sec = self.get_idle_seconds()
        if self.is_quiet_hours():
            # F-08: never claim a job that should_preempt() would abort immediately.
            if self.policy.preempt_on_user_active and idle_sec < self.policy.preempt_idle_threshold_sec:
                return False, "DEFER_USER_ACTIVE"
            return True, "ALLOW_QUIET_HOURS"

        if idle_sec < self.policy.min_idle_seconds:
            return False, "DEFER_USER_ACTIVE"

        return True, "ALLOW_USER_IDLE"

    def should_preempt(self) -> Tuple[bool, str]:
        """
        Called periodically during Stage 2 SLM inference.
        Returns (True, reason_code) if the user returned to active work and preemption is enabled.
        """
        if not self.policy.preempt_on_user_active:
            return False, "PREEMPT_DISABLED"
        if self.is_quiet_hours():
            # Even during quiet hours, yield if user actively types/moves mouse
            idle_sec = self.get_idle_seconds()
            if idle_sec < self.policy.preempt_idle_threshold_sec:
                return True, "PREEMPT_USER_RETURNED_QUIET_HOURS"
            return False, "CONTINUE_QUIET_HOURS"
        idle_sec = self.get_idle_seconds()
        if idle_sec < self.policy.preempt_idle_threshold_sec:
            return True, "PREEMPT_USER_RETURNED"
        return False, "CONTINUE_IDLE"
