"""Hardware probe and registry tier matching.

The probe is best-effort. A missing GPU is reported as unknown VRAM, not as zero,
unless the caller is on a machine that genuinely has no discrete adapter reading.
"""

from __future__ import annotations

import platform
import subprocess
import time
from typing import Any

_CACHE: dict[str, Any] = {"at": 0.0, "value": None}
_CACHE_SECONDS = 15.0


def probe_memory() -> tuple[float | None, float | None]:
    """Return (total_gb, free_gb)."""
    system = platform.system()
    if system == "Windows":
        return _windows_memory()
    if system == "Linux":
        return _linux_memory()
    return None, None


def _windows_memory() -> tuple[float | None, float | None]:
    try:
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return None, None
        total = round(stat.ullTotalPhys / (1024**3), 1)
        free = round(stat.ullAvailPhys / (1024**3), 1)
        return total, free
    except Exception:  # noqa: BLE001
        return None, None


def _linux_memory() -> tuple[float | None, float | None]:
    try:
        info: dict[str, int] = {}
        with open("/proc/meminfo", encoding="utf-8") as handle:
            for line in handle:
                key, _, rest = line.partition(":")
                parts = rest.strip().split()
                if parts and parts[0].isdigit():
                    info[key] = int(parts[0])
        total_kb = info.get("MemTotal")
        free_kb = info.get("MemAvailable", info.get("MemFree"))
        total = round(total_kb / (1024**2), 1) if total_kb else None
        free = round(free_kb / (1024**2), 1) if free_kb else None
        return total, free
    except Exception:  # noqa: BLE001
        return None, None


def probe_gpu() -> dict[str, Any]:
    nvidia = _nvidia_smi()
    if nvidia:
        return nvidia
    if platform.system() == "Windows":
        wmi = _wmi_gpu()
        if wmi:
            return wmi
    return {
        "gpu_name": None,
        "vram_gb": None,
        "vram_free_gb": None,
        "gpu_driver": None,
        "gpu_source": None,
    }


def _nvidia_smi() -> dict[str, Any] | None:
    try:
        completed = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.free,driver_version",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if completed.returncode != 0 or not completed.stdout.strip():
        return None
    line = completed.stdout.strip().splitlines()[0]
    parts = [part.strip() for part in line.split(",")]
    if len(parts) < 4:
        return None
    name, total_mib, free_mib, driver = parts[:4]
    try:
        total_gb = round(float(total_mib) / 1024, 1)
        free_gb = round(float(free_mib) / 1024, 1)
    except ValueError:
        return None
    return {
        "gpu_name": name,
        "vram_gb": total_gb,
        "vram_free_gb": free_gb,
        "gpu_driver": driver,
        "gpu_source": "nvidia-smi",
    }


def _wmi_gpu() -> dict[str, Any] | None:
    script = (
        "Get-CimInstance Win32_VideoController | "
        "Select-Object -First 1 Name, AdapterRAM | ConvertTo-Json -Compress"
    )
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True,
            text=True,
            timeout=6,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if completed.returncode != 0 or not completed.stdout.strip():
        return None
    try:
        import json

        data = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return None
    if isinstance(data, list):
        data = data[0] if data else {}
    name = data.get("Name")
    raw = data.get("AdapterRAM")
    vram = None
    # AdapterRAM is a signed 32-bit value and saturates near 4 GB.
    if isinstance(raw, int) and 256 * 1024**2 <= raw <= 3500 * 1024**2:
        vram = round(raw / (1024**3), 1)
    if not name and vram is None:
        return None
    return {
        "gpu_name": name,
        "vram_gb": vram,
        "vram_free_gb": None,
        "gpu_driver": None,
        "gpu_source": "wmi",
    }


def match_tier(
    ram_gb: float | None,
    vram_gb: float | None,
    tiers: dict[str, dict[str, Any]],
) -> str | None:
    """Pick the most specific registry tier this machine fits."""
    ram = ram_gb or 0
    vram = 0 if vram_gb is None else vram_gb
    candidates: list[tuple[float, float, str]] = []
    for tier_id, tier in tiers.items():
        ram_min = float(tier.get("ram_min", 0))
        vram_min = float(tier.get("vram_min", 0))
        vram_max = float(tier.get("vram_max", 10**9))
        if ram >= ram_min and vram_min <= vram < vram_max:
            candidates.append((ram_min, vram_min, tier_id))
    if not candidates:
        return None
    candidates.sort()
    return candidates[-1][2]


def probe_hardware(tiers: dict[str, dict[str, Any]] | None = None, *, refresh: bool = False) -> dict[str, Any]:
    now = time.monotonic()
    if not refresh and _CACHE["value"] is not None and now - _CACHE["at"] < _CACHE_SECONDS:
        cached = dict(_CACHE["value"])
        if tiers is not None:
            cached["tier_id"] = match_tier(cached.get("ram_gb"), cached.get("vram_gb"), tiers)
            cached["tier"] = tiers.get(cached["tier_id"]) if cached["tier_id"] else None
        return cached

    ram_gb, ram_free_gb = probe_memory()
    gpu = probe_gpu()
    result = {
        "cpu": platform.processor() or platform.machine(),
        "ram_gb": ram_gb,
        "ram_free_gb": ram_free_gb,
        **gpu,
    }
    if tiers is not None:
        result["tier_id"] = match_tier(ram_gb, result.get("vram_gb"), tiers)
        result["tier"] = tiers.get(result["tier_id"]) if result["tier_id"] else None
    _CACHE["at"] = now
    _CACHE["value"] = dict(result)
    return result


def clear_probe_cache() -> None:
    _CACHE["at"] = 0.0
    _CACHE["value"] = None
