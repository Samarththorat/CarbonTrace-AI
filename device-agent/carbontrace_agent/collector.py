"""Low-impact system telemetry collection.

Only process names and utilization are read. No command lines, paths, documents,
environment variables, credentials, or input events are collected.
"""

import ctypes
from datetime import datetime, timezone
from itertools import islice
import ntpath
import platform
import time
from typing import Any

import psutil


class TelemetryCollectionError(Exception):
    """Raised when a required system measurement cannot be collected."""


class _LastInputInfo(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


class _SystemPowerStatus(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("Reserved", ctypes.c_ubyte),
        ("BatteryLifeTime", ctypes.c_ulong),
        ("BatteryFullLifeTime", ctypes.c_ulong),
    ]


class WindowsMetrics:
    """Uses documented Windows APIs for last-input idle duration and battery."""

    @staticmethod
    def sample() -> tuple[float | None, float | None, str]:
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            user32 = ctypes.WinDLL("user32", use_last_error=True)
        except (AttributeError, OSError):
            return None, None, "unknown"

        idle_seconds = None
        battery_percent = None
        power_source = "unknown"

        try:
            last_input = _LastInputInfo()
            last_input.cbSize = ctypes.sizeof(_LastInputInfo)
            user32.GetLastInputInfo.argtypes = [ctypes.POINTER(_LastInputInfo)]
            user32.GetLastInputInfo.restype = ctypes.c_bool
            kernel32.GetTickCount64.restype = ctypes.c_ulonglong
            if user32.GetLastInputInfo(ctypes.byref(last_input)):
                tick_now = int(kernel32.GetTickCount64()) & 0xFFFFFFFF
                elapsed_ms = (tick_now - int(last_input.dwTime)) & 0xFFFFFFFF
                idle_seconds = round(elapsed_ms / 1000, 2)
        except (AttributeError, OSError, ctypes.ArgumentError):
            pass

        try:
            status = _SystemPowerStatus()
            kernel32.GetSystemPowerStatus.argtypes = [
                ctypes.POINTER(_SystemPowerStatus)
            ]
            kernel32.GetSystemPowerStatus.restype = ctypes.c_bool
            if kernel32.GetSystemPowerStatus(ctypes.byref(status)):
                if status.ACLineStatus == 0:
                    power_source = "battery"
                elif status.ACLineStatus == 1:
                    power_source = "ac"
                if status.BatteryLifePercent <= 100 and not (status.BatteryFlag & 128):
                    battery_percent = float(status.BatteryLifePercent)
        except (AttributeError, OSError, ctypes.ArgumentError):
            pass

        return idle_seconds, battery_percent, power_source


class TelemetryCollector:
    def __init__(
        self,
        max_processes: int = 10,
        psutil_module: Any = psutil,
        platform_name: str | None = None,
        windows_metrics: Any = WindowsMetrics,
    ) -> None:
        if max_processes <= 0:
            raise ValueError("max_processes must be greater than zero")
        self.max_processes = max_processes
        self._psutil = psutil_module
        self._platform_name = platform_name or platform.system()
        self._windows_metrics = windows_metrics

    def _processes(self) -> list[dict[str, Any]]:
        processes = []
        candidates = self._psutil.process_iter(attrs=["name", "memory_percent"])
        for process in islice(candidates, self.max_processes):
            try:
                info = process.info
                raw_name = info.get("name")
                if not raw_name:
                    continue
                name = ntpath.basename(str(raw_name).replace("/", "\\")).strip()
                if not name:
                    continue
                cpu_percent = process.cpu_percent(interval=None)
                memory_percent = info.get("memory_percent")
                processes.append(
                    {
                        "name": name,
                        "cpu_percent": round(
                            min(100.0, max(0.0, float(cpu_percent or 0))), 2
                        ),
                        "memory_percent": round(
                            min(100.0, max(0.0, float(memory_percent or 0))), 2
                        ),
                    }
                )
            except (
                self._psutil.Error,
                OSError,
                TypeError,
                ValueError,
                AttributeError,
            ):
                continue
        processes.sort(
            key=lambda item: (item["cpu_percent"], item["memory_percent"]),
            reverse=True,
        )
        return processes[: self.max_processes]

    def collect(self, device_id: str) -> dict[str, Any]:
        try:
            cpu_percent = float(self._psutil.cpu_percent(interval=None))
            memory_percent = float(self._psutil.virtual_memory().percent)
            uptime_seconds = max(0, int(time.time() - self._psutil.boot_time()))
            processes = self._processes()
        except (self._psutil.Error, OSError, TypeError, ValueError) as error:
            raise TelemetryCollectionError("Required system telemetry is unavailable") from error
        idle_seconds = None
        battery_percent = None
        power_source = "unknown"
        if self._platform_name == "Windows":
            idle_seconds, battery_percent, power_source = self._windows_metrics.sample()

        return {
            "device_id": device_id,
            "timestamp": datetime.now(timezone.utc)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z"),
            "cpu_utilization_percent": round(min(100.0, max(0.0, cpu_percent)), 2),
            "memory_utilization_percent": round(
                min(100.0, max(0.0, memory_percent)), 2
            ),
            "gpu_utilization_percent": None,
            "uptime_seconds": uptime_seconds,
            "idle_seconds": idle_seconds,
            "battery_percent": battery_percent,
            "power_source": power_source,
            "cpu_energy_joules": None,
            "measurement_type": "unavailable",
            "processes": processes,
        }
