#!/usr/bin/env python3
"""Unit tests for standalone production kits (`tools/mlx_guard.py` & `tools/silent_browser_upload.py`)."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from tools import mlx_guard, silent_browser_upload


class TestMlxGuard(unittest.TestCase):
    def test_compute_safe_mlx_limits_24gib(self) -> None:
        lim = mlx_guard.compute_safe_mlx_limits(mem_bytes=24 * mlx_guard.GIB)
        self.assertEqual(lim["system_ram_gib"], 24.0)
        self.assertEqual(lim["memory_limit_gb"], 10.0)
        self.assertEqual(lim["cache_limit_gb"], 1.0)
        self.assertEqual(lim["wired_limit_gb"], 6.0)

    def test_compute_safe_mlx_limits_16gib(self) -> None:
        lim = mlx_guard.compute_safe_mlx_limits(mem_bytes=16 * mlx_guard.GIB)
        self.assertEqual(lim["system_ram_gib"], 16.0)
        self.assertLessEqual(lim["memory_limit_gb"], 7.0)
        self.assertLessEqual(lim["wired_limit_gb"], 4.0)
        self.assertLessEqual(lim["cache_limit_gb"], 1.0)

    def test_gpu_lock_acquire_contend_and_release(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            lock_file = os.path.join(td, "test_gpu.lock")
            with mlx_guard.MlxGpuLock(lock_file, tag="holder_a", verbose=False) as lock_a:
                self.assertEqual(lock_a.waited_s, 0.0)
                with self.assertRaises(mlx_guard.MlxLockTimeoutError):
                    mlx_guard.MlxGpuLock(lock_file, tag="contender_b", no_wait=True, verbose=False).acquire()
            # Re-acquiring after release succeeds immediately
            with mlx_guard.MlxGpuLock(lock_file, tag="holder_c", no_wait=True, verbose=False):
                pass

    def test_format_telemetry_line(self) -> None:
        line = mlx_guard.format_telemetry_line({
            "label": "unit",
            "rss_mb": 512.0,
            "peak_rss_mb": 640.0,
            "mlx_active_mb": 120.5,
            "mlx_cache_mb": 0.0,
            "mlx_peak_mb": 250.0,
            "swap_used_mb": 100.0,
            "swap_total_mb": 2048.0,
            "mem_free_pct": 55.0,
            "disk_free_gib": 80.5,
        })
        self.assertIn("[mlx_guard][unit]", line)
        self.assertIn("RSS=512.0MB", line)
        self.assertIn("MLX[act=120.5MB", line)


class TestSilentBrowserUpload(unittest.TestCase):
    def test_screen_lock_env_overrides(self) -> None:
        prev = os.environ.get("SILENT_UPLOAD_FORCE_LOCKED")
        try:
            os.environ["SILENT_UPLOAD_FORCE_LOCKED"] = "1"
            self.assertTrue(silent_browser_upload.is_macos_screen_locked())
            os.environ["SILENT_UPLOAD_FORCE_LOCKED"] = "0"
            self.assertFalse(silent_browser_upload.is_macos_screen_locked())
        finally:
            if prev is None:
                os.environ.pop("SILENT_UPLOAD_FORCE_LOCKED", None)
            else:
                os.environ["SILENT_UPLOAD_FORCE_LOCKED"] = prev

    def test_pending_unlock_queue_idempotent_and_flush(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            qpath = os.path.join(td, "pending_unlock.json")
            q = silent_browser_upload.PendingUnlockQueue(qpath)
            e1 = q.enqueue("post:EP05", {"title": "EP05", "mode": "scheduled"})
            self.assertEqual(e1["status"], "pending_unlock")
            self.assertEqual(e1["blocked_count"], 1)

            # Second enqueue with same key increments blocked_count without duplicating
            e2 = q.enqueue("post:EP05", {"title": "EP05", "mode": "scheduled"})
            self.assertEqual(e2["blocked_count"], 2)
            self.assertEqual(len(q.list_pending()), 1)

            # Mark flushed
            self.assertTrue(q.mark_flushed("post:EP05", {"url": "https://example.com/1"}))
            self.assertEqual(len(q.list_pending()), 0)

    def test_click_interceptor_js_contains_file_guard(self) -> None:
        js = silent_browser_upload.build_click_interceptor_js(include_iframes=True)
        self.assertIn("HTMLInputElement.prototype.click", js)
        self.assertIn('this.type === "file"', js)
        self.assertIn("contentWindow", js)

    def test_skills_exist_for_standalone_kits(self) -> None:
        for name in ("mlx-apple-silicon-guard", "silent-browser-upload"):
            skill_md = REPO_ROOT / ".agents" / "skills" / name / "SKILL.md"
            self.assertTrue(skill_md.exists(), f"Missing {skill_md}")
            content = skill_md.read_text(encoding="utf-8")
            self.assertNotIn("/Users/", content)


if __name__ == "__main__":
    unittest.main()
