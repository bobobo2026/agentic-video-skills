---
name: mlx-apple-silicon-guard
description: Apple Silicon unified-memory safety guardrails for local MLX / PyTorch MPS / headless Chrome pipelines (24GB Mac battle-tested). Prevents `watchdogd` kernel panics, 20-swapfile disk exhaustion, and Metal OOM crashes via `fcntl.flock` exclusive GPU lock, strict MLX memory/cache/wired caps, subprocess batch isolation, and zero-PNG memory piping.
---

# Apple Silicon MLX Hardware Guardrail (`mlx-apple-silicon-guard` · v1.0)

> Companion runnable module: [`tools/mlx_guard.py`](../../../tools/mlx_guard.py) (zero third-party dependencies, Python stdlib only).

## Why Local MLX + Headless Chrome Crashes 24 GiB Macs

On Apple Silicon unified-memory machines (16–24 GiB RAM):
1. **Unbounded MLX allocator cache**: By default, `mlx.core` can set `cache_limit` up to ~95% of physical RAM (`~22.8 GiB` on a 24 GiB Mac). Variable-length TTS/LLM tensors fragment Metal buffers until macOS spawns 15–20 GB of swapfiles.
2. **Concurrent GPU contention**: Running headless Chromium WebGL rendering (`--preview` / `ffmpeg`) simultaneously with local MLX inference starves `watchdogd` (>90s timeout → instant kernel panic reboot).
3. **Temp PNG frame dumps**: Writing 1,500–6,000 raw 1080p PNG frames to SSD eats 10–25 GiB of disk headroom right when macOS needs swap space most.

## Mandatory 5-Point Hardware Safety Protocol

1. **Preflight before loading any model**:
   - Require `>= 15 GiB` free on `/`, swap `< 8 GiB`, and `memory_pressure -Q` free `>= 12%`.
2. **Cross-process exclusive GPU mutex (`MlxGpuLock`)**:
   - Wrap every MLX / MPS job in `with MlxGpuLock(tag="...", timeout=1800.0):` (uses `fcntl.flock` without unlinking the lockfile, avoiding inode races; contending jobs log the current holder PID and wait cleanly).
3. **Hard MLX caps + process niceness (`nice +10`)**:
   - On 24 GiB Macs: default `memory_limit=10.0 GiB / cache_limit=1.0 GiB / wired_limit=6.0 GiB`; under heavy IDE/browser load tighten to **`7.5 GiB / 0.5 GiB / 5.0 GiB`**.
   - Raise niceness (`lower_process_priority(10)`) so macOS `watchdogd` always wins CPU scheduling.
4. **Subprocess batch isolation (`--batch-size 2 --resume`)**:
   - Run 2–4 inference items per child Python process so OS exit reclaims 100% of Metal / PyTorch MPS / Python fragmented buffers between batches.
5. **Zero-PNG memory pipe to FFmpeg (`image2pipe`)**:
   - Pipe rendered JPEG/raw frames straight into `ffmpeg -f image2pipe` and restart headless Chromium every `<= 420` frames (deterministic `renderAt(t)` pure function) to reclaim WebGL textures with zero disk bloat.

## Quick Drop-In Snippet

```python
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
with MlxGpuLock(tag="local_tts", timeout=1800.0):
    lower_process_priority(10)
    configure_mlx_limits(memory_limit_gb=7.5, cache_limit_gb=0.5, wired_limit_gb=5.0)
    # Run batch inference...
    release_mlx_memory()
    print(format_telemetry_line(snapshot_telemetry("batch_done")))
```
