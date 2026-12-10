#!/usr/bin/env python3
"""Zero-dependency macOS Apple Silicon MLX safety guardrails.

Drop-in module for local MLX / PyTorch MPS / WebGL workloads on unified-memory
Apple Silicon Macs (e.g. 16 GiB / 24 GiB M-series) to prevent:
  - Concurrent MLX/GPU processes racing for unified memory;
  - Unbounded MLX allocator cache / wired memory starving macOS `watchdogd`;
  - Launching heavy inference when `/` disk space or swap headroom is critically low.

Usage:
    from tools.mlx_guard import (
        MlxGpuLock,
        configure_mlx_limits,
        lower_process_priority,
        preflight_check,
        release_mlx_memory,
        snapshot_telemetry,
        format_telemetry_line,
    )

    preflight_check(min_disk_gib=15.0, max_swap_mb=8192.0)
    with MlxGpuLock(tag="tts_batch", timeout=1800.0):
        lower_process_priority(10)
        configure_mlx_limits(memory_limit_gb=7.5, cache_limit_gb=0.5, wired_limit_gb=5.0)
        # ... run inference ...
        release_mlx_memory()
"""

from __future__ import annotations

import errno
import fcntl
import gc
import json
import os
import re
import resource
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_LOCK_PATH = os.environ.get("MLX_GUARD_LOCK_PATH", "/tmp/agentic_mlx_gpu.lock")
DEFAULT_MIN_DISK_GIB = 15.0
DEFAULT_WARN_SWAP_MB = 4096.0
DEFAULT_MAX_SWAP_MB = 8192.0
DEFAULT_WARN_FREE_MEM_PCT = 25.0
DEFAULT_MIN_FREE_MEM_PCT = 12.0
DEFAULT_NICENESS = 10
DEFAULT_INTER_STEP_SLEEP_S = 0.35

GIB = 1024 ** 3
MIB = 1024 ** 2


class MlxGuardError(RuntimeError):
    """Base error raised by MLX guardrails."""


class MlxLockTimeoutError(MlxGuardError):
    """Raised when the cross-process MLX GPU lock cannot be acquired in time."""


class MlxPreflightError(MlxGuardError):
    """Raised when preflight disk/swap/memory checks fail."""


def _run_cmd_text(cmd: List[str], timeout: float = 3.0) -> str:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        return proc.stdout.strip()
    except Exception:
        return ""


def get_system_memory_bytes() -> int:
    """Return total physical unified memory in bytes via macOS sysctl / POSIX sysconf."""
    out = _run_cmd_text(["sysctl", "-n", "hw.memsize"])
    if out.isdigit():
        return int(out)
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        if pages > 0 and page_size > 0:
            return int(pages * page_size)
    except Exception:
        pass
    return 24 * GIB


def get_disk_free_gib(path: str = "/") -> float:
    """Return available disk space in GiB."""
    du = shutil.disk_usage(path)
    return round(du.free / GIB, 2)


def get_swap_usage() -> Dict[str, Any]:
    """Parse macOS `sysctl -n vm.swapusage` into MB metrics."""
    raw = _run_cmd_text(["sysctl", "-n", "vm.swapusage"])
    result: Dict[str, Any] = {
        "total_mb": None,
        "used_mb": None,
        "free_mb": None,
        "raw": raw,
    }
    if not raw:
        return result

    def _parse_val(key: str) -> Optional[float]:
        m = re.search(rf"{key}\s*=\s*([0-9.]+)\s*([KMGTP]?)", raw, flags=re.I)
        if not m:
            return None
        val = float(m.group(1))
        unit = m.group(2).upper()
        if unit == "G":
            return round(val * 1024.0, 2)
        if unit == "K":
            return round(val / 1024.0, 2)
        if unit == "T":
            return round(val * 1024.0 * 1024.0, 2)
        return round(val, 2)

    result["total_mb"] = _parse_val("total")
    result["used_mb"] = _parse_val("used")
    result["free_mb"] = _parse_val("free")
    return result


def get_memory_pressure_free_pct() -> Optional[float]:
    """Return macOS `System-wide memory free percentage` via `memory_pressure -Q`."""
    out = _run_cmd_text(["memory_pressure", "-Q"], timeout=4.0)
    m = re.search(r"System-wide memory free percentage:\s*([0-9.]+)%", out)
    if m:
        return round(float(m.group(1)), 1)
    return None


def get_process_rss_mb(pid: Optional[int] = None) -> Tuple[float, float]:
    """Return `(current_rss_mb, peak_rss_mb)` for the given or current process."""
    target_pid = pid or os.getpid()
    cur_mb = 0.0
    try:
        out = _run_cmd_text(["ps", "-o", "rss=", "-p", str(target_pid)], timeout=2.0)
        if out.strip().isdigit():
            cur_mb = round(int(out.strip()) / 1024.0, 1)
    except Exception:
        cur_mb = 0.0

    peak_mb = cur_mb
    if target_pid == os.getpid():
        ru = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        peak_bytes = ru if sys.platform == "darwin" else ru * 1024
        peak_mb = round(max(cur_mb * MIB, peak_bytes) / MIB, 1)
    return cur_mb, peak_mb


def _call_mlx_attr(mx: Any, name: str, *args: Any) -> Tuple[bool, Any]:
    """Call `mx.<name>` or fallback `mx.metal.<name>` across MLX versions."""
    fn = getattr(mx, name, None)
    if callable(fn):
        return True, fn(*args)
    metal = getattr(mx, "metal", None)
    fn_metal = getattr(metal, name, None) if metal is not None else None
    if callable(fn_metal):
        return True, fn_metal(*args)
    return False, None


def get_mlx_memory_stats() -> Dict[str, Optional[float]]:
    """Read MLX active/cache/peak memory in MB if `mlx.core` is already imported."""
    stats: Dict[str, Optional[float]] = {
        "active_mb": None,
        "cache_mb": None,
        "peak_mb": None,
    }
    mx = sys.modules.get("mlx.core")
    if mx is None:
        return stats
    for key, attr in (
        ("active_mb", "get_active_memory"),
        ("cache_mb", "get_cache_memory"),
        ("peak_mb", "get_peak_memory"),
    ):
        ok, val = _call_mlx_attr(mx, attr)
        if ok and isinstance(val, (int, float)):
            stats[key] = round(val / MIB, 1)
    return stats


def _get_ancestor_pids() -> set[int]:
    """Collect current PID and ancestors to exclude our own parent wrapper."""
    ancestors: set[int] = set()
    cur = os.getpid()
    for _ in range(16):
        if cur <= 1 or cur in ancestors:
            break
        ancestors.add(cur)
        out = _run_cmd_text(["ps", "-o", "ppid=", "-p", str(cur)], timeout=1.5)
        if not out.strip().isdigit():
            break
        cur = int(out.strip())
    return ancestors


def detect_other_gpu_processes(
    patterns: Tuple[str, ...] = ("avatar_pip.py", "musetalk", "latentsync", "tts_pipeline.py", "mlx_indextts", "mlx_lm"),
) -> List[Dict[str, Any]]:
    """Inspect `ps` for other active MLX/GPU Python processes outside our lineage."""
    ancestors = _get_ancestor_pids()
    out = _run_cmd_text(["ps", "-axo", "pid=,ppid=,rss=,command="], timeout=3.0)
    hits: List[Dict[str, Any]] = []
    for line in out.splitlines():
        parts = line.strip().split(None, 3)
        if len(parts) < 4:
            continue
        pid_s, ppid_s, rss_s, cmd = parts
        if not (pid_s.isdigit() and ppid_s.isdigit()):
            continue
        pid = int(pid_s)
        ppid = int(ppid_s)
        if pid in ancestors or ppid in ancestors:
            continue
        low = cmd.lower()
        if "python" not in low:
            continue
        if any(p.lower() in low for p in patterns):
            rss_mb = round(int(rss_s) / 1024.0, 1) if rss_s.isdigit() else 0.0
            hits.append({"pid": pid, "rss_mb": rss_mb, "command": cmd})
    return hits


def compute_safe_mlx_limits(
    mem_bytes: Optional[int] = None,
    memory_limit_gb: Optional[float] = None,
    cache_limit_gb: Optional[float] = None,
    wired_limit_gb: Optional[float] = None,
) -> Dict[str, float]:
    """Compute conservative MLX memory/cache/wired caps (GiB) based on host RAM.

    For a 24 GiB Apple Silicon Mac:
      - memory_limit_gb: 10.0 GiB (vs unsafe ~16-22 GiB default)
      - cache_limit_gb:   1.0 GiB (prevents variable-length KV/CFM buffer hoarding)
      - wired_limit_gb:   6.0 GiB (leaves non-wired headroom for macOS VM & watchdogd)
    """
    total_gib = (mem_bytes or get_system_memory_bytes()) / GIB
    mem_lim = memory_limit_gb if memory_limit_gb is not None else round(min(10.0, max(4.0, total_gib * 0.42)), 2)
    cache_lim = cache_limit_gb if cache_limit_gb is not None else round(min(1.0, max(0.5, total_gib * 0.045)), 2)
    wired_lim = wired_limit_gb if wired_limit_gb is not None else round(min(6.0, max(3.0, total_gib * 0.25)), 2)
    if wired_lim > mem_lim:
        wired_lim = mem_lim
    if cache_lim > mem_lim:
        cache_lim = round(mem_lim * 0.2, 2)
    return {
        "system_ram_gib": round(total_gib, 2),
        "memory_limit_gb": mem_lim,
        "cache_limit_gb": cache_lim,
        "wired_limit_gb": wired_lim,
    }


def configure_mlx_limits(
    memory_limit_gb: Optional[float] = None,
    cache_limit_gb: Optional[float] = None,
    wired_limit_gb: Optional[float] = None,
    verbose: bool = True,
) -> Dict[str, Any]:
    """Apply conservative MLX memory, cache, and wired caps (auto-detecting MLX API)."""
    import mlx.core as mx

    plan = compute_safe_mlx_limits(
        memory_limit_gb=memory_limit_gb,
        cache_limit_gb=cache_limit_gb,
        wired_limit_gb=wired_limit_gb,
    )
    applied: Dict[str, Any] = dict(plan)

    ok_info, dev_info = _call_mlx_attr(mx, "device_info")
    if ok_info and isinstance(dev_info, dict):
        max_ws = dev_info.get("max_recommended_working_set_size")
        if isinstance(max_ws, (int, float)) and max_ws > 0:
            safe_ws_gb = round((max_ws * 0.45) / GIB, 2)
            if plan["wired_limit_gb"] > safe_ws_gb:
                plan["wired_limit_gb"] = safe_ws_gb
                applied["wired_limit_gb"] = safe_ws_gb
        applied["device_name"] = dev_info.get("device_name")

    for key, attr in (
        ("memory_limit_gb", "set_memory_limit"),
        ("cache_limit_gb", "set_cache_limit"),
        ("wired_limit_gb", "set_wired_limit"),
    ):
        val_gb = plan[key]
        if val_gb is None or val_gb <= 0:
            applied[f"{attr}_applied"] = False
            continue
        try:
            ok, prev = _call_mlx_attr(mx, attr, int(val_gb * GIB))
            applied[f"{attr}_applied"] = ok
            if ok and isinstance(prev, (int, float)):
                applied[f"{attr}_prev_gb"] = round(prev / GIB, 2)
        except Exception as exc:
            applied[f"{attr}_applied"] = False
            applied[f"{attr}_error"] = str(exc)

    if verbose:
        print(
            f"[mlx_guard] RAM={applied['system_ram_gib']} GiB | "
            f"memory_limit={applied['memory_limit_gb']} GiB | "
            f"cache_limit={applied['cache_limit_gb']} GiB | "
            f"wired_limit={applied['wired_limit_gb']} GiB",
            flush=True,
        )
    return applied


def lower_process_priority(niceness: int = DEFAULT_NICENESS, verbose: bool = True) -> int:
    """Ensure current process nice value >= `niceness` so `watchdogd` is never starved."""
    if niceness <= 0:
        return 0
    try:
        current = os.nice(0)
        delta = niceness - current
        new_nice = os.nice(delta) if delta > 0 else current
        if verbose:
            print(f"[mlx_guard] Process scheduling niceness set to {new_nice} (prev={current})", flush=True)
        return new_nice
    except Exception as exc:
        if verbose:
            print(f"[mlx_guard][WARN] Could not raise niceness to {niceness}: {exc}", flush=True)
        return 0


def release_mlx_memory(sleep_s: float = DEFAULT_INTER_STEP_SLEEP_S) -> None:
    """Explicitly flush MLX cache, Python GC, and PyTorch MPS cache, then yield."""
    gc.collect()
    mx = sys.modules.get("mlx.core")
    if mx is not None:
        try:
            _call_mlx_attr(mx, "clear_cache")
        except Exception:
            pass
    torch_mod = sys.modules.get("torch")
    if torch_mod is not None:
        try:
            mps = getattr(torch_mod, "mps", None)
            if mps is not None and hasattr(mps, "is_available") and mps.is_available():
                if hasattr(mps, "empty_cache"):
                    mps.empty_cache()
        except Exception:
            pass
    gc.collect()
    if sleep_s and sleep_s > 0:
        time.sleep(sleep_s)


def snapshot_telemetry(label: str = "") -> Dict[str, Any]:
    """Capture current process RSS, MLX memory, swap, memory pressure, and disk headroom."""
    cur_rss, peak_rss = get_process_rss_mb()
    mlx_mem = get_mlx_memory_stats()
    swap = get_swap_usage()
    return {
        "label": label,
        "ts": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "pid": os.getpid(),
        "rss_mb": cur_rss,
        "peak_rss_mb": peak_rss,
        "mlx_active_mb": mlx_mem["active_mb"],
        "mlx_cache_mb": mlx_mem["cache_mb"],
        "mlx_peak_mb": mlx_mem["peak_mb"],
        "swap_used_mb": swap["used_mb"],
        "swap_total_mb": swap["total_mb"],
        "swap_free_mb": swap["free_mb"],
        "disk_free_gib": get_disk_free_gib("/"),
        "mem_free_pct": get_memory_pressure_free_pct(),
    }


def format_telemetry_line(t: Dict[str, Any]) -> str:
    """Format a compact single-line telemetry summary for logs."""
    parts = [f"RSS={t['rss_mb']}MB(peak {t['peak_rss_mb']}MB)"]
    if t.get("mlx_active_mb") is not None:
        parts.append(
            f"MLX[act={t['mlx_active_mb']}MB,cache={t['mlx_cache_mb']}MB,peak={t['mlx_peak_mb']}MB]"
        )
    if t.get("swap_used_mb") is not None:
        parts.append(f"swap={t['swap_used_mb']}/{t['swap_total_mb']}MB")
    if t.get("mem_free_pct") is not None:
        parts.append(f"mem_free={t['mem_free_pct']}%")
    parts.append(f"disk_free={t['disk_free_gib']}GiB")
    prefix = f"[mlx_guard][{t['label']}]" if t.get("label") else "[mlx_guard]"
    return f"{prefix} " + " | ".join(parts)


def preflight_check(
    *,
    min_disk_gib: float = DEFAULT_MIN_DISK_GIB,
    max_swap_mb: float = DEFAULT_MAX_SWAP_MB,
    warn_swap_mb: float = DEFAULT_WARN_SWAP_MB,
    min_free_mem_pct: float = DEFAULT_MIN_FREE_MEM_PCT,
    warn_free_mem_pct: float = DEFAULT_WARN_FREE_MEM_PCT,
    disk_path: str = "/",
    check_other_gpu_procs: bool = True,
    verbose: bool = True,
) -> Dict[str, Any]:
    """Verify `/` disk headroom, swap usage, and memory pressure before running MLX."""
    disk_free = get_disk_free_gib(disk_path)
    swap = get_swap_usage()
    mem_free_pct = get_memory_pressure_free_pct()
    other_gpu = detect_other_gpu_processes() if check_other_gpu_procs else []
    warnings_list: List[str] = []
    errors_list: List[str] = []

    if min_disk_gib > 0 and disk_free < min_disk_gib:
        errors_list.append(
            f"Disk '{disk_path}' free {disk_free:.2f} GiB < safe floor {min_disk_gib:.2f} GiB. "
            "macOS needs swap headroom under unified memory pressure to avoid LOW swap / watchdogd panic."
        )

    swap_used = swap.get("used_mb")
    if swap_used is not None:
        if max_swap_mb > 0 and swap_used >= max_swap_mb:
            errors_list.append(
                f"System swap used {swap_used:.1f} MB (total {swap.get('total_mb')} MB) >= limit {max_swap_mb:.0f} MB. "
                "Aborting MLX launch to avoid swap exhaustion."
            )
        elif warn_swap_mb > 0 and swap_used >= warn_swap_mb:
            warnings_list.append(
                f"Elevated swap usage ({swap_used:.1f} MB / {swap.get('total_mb')} MB); use small batch subprocess isolation."
            )

    if mem_free_pct is not None:
        if min_free_mem_pct > 0 and mem_free_pct < min_free_mem_pct:
            errors_list.append(
                f"System free memory {mem_free_pct:.1f}% < floor {min_free_mem_pct:.1f}%; refusing MLX start to protect watchdogd."
            )
        elif warn_free_mem_pct > 0 and mem_free_mem_pct < warn_free_mem_pct:
            warnings_list.append(f"Low system free memory ({mem_free_pct:.1f}%); avoid concurrent headless browser rendering.")

    if other_gpu:
        desc = "; ".join(f"PID={p['pid']}(RSS={p['rss_mb']}MB) {p['command'][:80]}" for p in other_gpu)
        warnings_list.append(f"Other local AI/GPU Python processes detected: {desc}")

    report: Dict[str, Any] = {
        "disk_path": disk_path,
        "disk_free_gib": disk_free,
        "min_disk_gib": min_disk_gib,
        "swap": swap,
        "max_swap_mb": max_swap_mb,
        "mem_free_pct": mem_free_pct,
        "min_free_mem_pct": min_free_mem_pct,
        "other_gpu_processes": other_gpu,
        "warnings": warnings_list,
        "errors": errors_list,
    }

    if verbose:
        print(
            f"[mlx_guard][preflight] disk_free={disk_free:.2f} GiB (min {min_disk_gib:.1f}) | "
            f"swap={swap_used}/{swap.get('total_mb')} MB (max {max_swap_mb:.0f}) | "
            f"mem_free={mem_free_pct}%",
            flush=True,
        )
        for w in warnings_list:
            print(f"[mlx_guard][WARN] {w}", flush=True)

    if errors_list:
        raise MlxPreflightError("\n".join(errors_list))

    return report


class MlxGpuLock:
    """Cross-process exclusive GPU lock backed by `fcntl.flock`.

    Never truncates the lock file before acquiring the lock, so contending
    processes can accurately inspect and log the current holder's PID & command.
    Never unlinks the lock file on release to avoid inode races.
    """

    def __init__(
        self,
        lock_path: str = DEFAULT_LOCK_PATH,
        *,
        tag: str = "mlx_job",
        timeout: Optional[float] = None,
        no_wait: bool = False,
        poll_interval: float = 0.5,
        log_interval: float = 15.0,
        verbose: bool = True,
    ) -> None:
        self.lock_path = Path(lock_path)
        self.tag = tag
        self.timeout = 0.0 if no_wait else timeout
        self.no_wait = no_wait
        self.poll_interval = max(0.05, poll_interval)
        self.log_interval = max(2.0, log_interval)
        self.verbose = verbose
        self._fd: Optional[int] = None
        self.waited_s: float = 0.0

    def _read_holder_info(self) -> Dict[str, Any]:
        try:
            text = self.lock_path.read_text(encoding="utf-8", errors="replace").strip()
            if text:
                data = json.loads(text)
                if isinstance(data, dict):
                    pid = data.get("pid")
                    if isinstance(pid, int):
                        live_cmd = _run_cmd_text(["ps", "-o", "command=", "-p", str(pid)], timeout=1.5)
                        if live_cmd:
                            data["live_cmd"] = live_cmd
                    return data
        except Exception:
            pass
        return {}

    def _format_holder(self, info: Dict[str, Any]) -> str:
        if not info:
            return "holder=unknown"
        pid = info.get("pid", "?")
        tag = info.get("tag", "?")
        cmd = info.get("live_cmd") or info.get("cmd") or ""
        since = info.get("acquired_at", "")
        cmd_short = (cmd[:110] + "...") if len(cmd) > 113 else cmd
        return f"PID={pid} tag={tag} since={since} cmd='{cmd_short}'"

    def acquire(self) -> "MlxGpuLock":
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(self.lock_path), os.O_CREAT | os.O_RDWR, 0o666)
        start = time.monotonic()
        last_log = -1e9

        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK):
                    os.close(fd)
                    raise
                elapsed = time.monotonic() - start
                holder = self._read_holder_info()
                holder_str = self._format_holder(holder)

                if self.no_wait or (self.timeout is not None and elapsed >= self.timeout):
                    os.close(fd)
                    mode_desc = "--no-wait" if self.no_wait else f"timeout={self.timeout}s"
                    raise MlxLockTimeoutError(
                        f"Could not acquire MLX GPU lock ({self.lock_path}, {mode_desc}); "
                        f"current holder: {holder_str}"
                    )

                if self.verbose and (elapsed - last_log >= self.log_interval or last_log < 0):
                    print(
                        f"[mlx_guard][lock] Waiting for GPU lock ({self.lock_path}, {elapsed:.1f}s) | "
                        f"holder: {holder_str}",
                        flush=True,
                    )
                    last_log = elapsed
                time.sleep(self.poll_interval)

        self._fd = fd
        self.waited_s = round(time.monotonic() - start, 2)

        meta = {
            "pid": os.getpid(),
            "tag": self.tag,
            "cmd": " ".join(sys.argv),
            "acquired_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        }
        payload = (json.dumps(meta, ensure_ascii=False) + "\n").encode("utf-8")
        try:
            os.ftruncate(fd, 0)
            os.lseek(fd, 0, os.SEEK_SET)
            os.write(fd, payload)
            os.fsync(fd)
        except Exception:
            pass

        if self.verbose:
            wait_note = f" (waited {self.waited_s:.1f}s)" if self.waited_s >= 0.5 else ""
            print(f"[mlx_guard][lock] Acquired {self.lock_path} (PID={os.getpid()}, tag={self.tag}){wait_note}", flush=True)
        return self

    def release(self) -> None:
        if self._fd is None:
            return
        fd = self._fd
        self._fd = None
        try:
            os.ftruncate(fd, 0)
            os.lseek(fd, 0, os.SEEK_SET)
        except Exception:
            pass
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        except Exception:
            pass
        try:
            os.close(fd)
        except Exception:
            pass
        if self.verbose:
            print(f"[mlx_guard][lock] Released {self.lock_path} (PID={os.getpid()})", flush=True)

    def __enter__(self) -> "MlxGpuLock":
        return self.acquire()

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.release()


if __name__ == "__main__":
    print(format_telemetry_line(snapshot_telemetry("cli_check")))
    print(json.dumps(compute_safe_mlx_limits(), indent=2))
