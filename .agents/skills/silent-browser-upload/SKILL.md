---
name: silent-browser-upload
description: Zero-OAuth, zero-NSOpenPanel silent browser automation & multi-platform scheduled publishing kit (macOS + Chrome). Covers `HTMLInputElement.prototype.click` interception, 2 MiB chunked `DataTransfer` injection across Shadow DOM / iframes, React/Semi controlled DatePicker readback guards, and PIT-025 macOS screen-lock pre-gating.
---

# Zero-Popup Silent Browser Upload & Scheduling (`silent-browser-upload` · v1.0)

> Companion runnable module: [`tools/silent_browser_upload.py`](../../../tools/silent_browser_upload.py) (zero third-party dependencies, Python stdlib only).

## Why Standard Browser Automation Breaks in Real Multi-Platform Publishing

1. **macOS `NSOpenPanel` deadlock**: Clicking a web upload button pops a native OS file picker that blocks AppleScript / JS execution indefinitely.
2. **Focus stealing**: Launching new browser windows or bringing Chrome to front interrupts your active work.
3. **Silent controlled-input failures**: Writing `input.value = "2026-12-12 20:00"` on React / Semi Design / Polymer DatePickers leaves internal state untouched — clicking Publish silently posts **immediately** instead of scheduling!
4. **Overnight lock-screen freeze (`PIT-025`)**: When macOS is locked (`CGSSessionScreenIsLocked=True`), WindowServer sets Chrome to `visibilityState=hidden` and `rAF=0`, causing modern SPA uploaders to hang silently.
5. **The `/\b\d{1,2}%\b/` upload-progress regex trap**: `%` is NOT a regex word char (`\w`), so `\b` NEVER matches after `%`. Progress checks using `/\b\d{1,2}%\b/` return `false` at 85% and click "Choose Cover" prematurely!

## Mandatory 6-Point Production Guardrails

1. **Screen-lock pre-gate first (`PIT-025`)**: Always call `is_macos_screen_locked()` before touching Chrome. If locked, enqueue into `PendingUnlockQueue` (`fcntl.flock` atomic JSON) and exit cleanly with **zero fake ledgers**.
2. **Cross-profile account lock**: Verify logged-in `uid` / `short_id` / channel ID via same-origin XHR before uploading; never assume Chrome window #1 is the right account.
3. **Intercept `HTMLInputElement.prototype.click` (including iframes / Wujie Shadow DOM)**: Patch `HTMLInputElement.prototype.click` to swallow `this.type === "file"` clicks, then inject files silently via `inject_file_to_input()` (2 MiB base64 chunks → `new win.File()` + `new win.DataTransfer()`).
4. **Verify upload completion via DOM state, never `%` word-boundary regex**: Assert `!!document.querySelector("video")` and absence of active upload indicators (`<progress>`, cancel-upload text).
5. **Mandatory post-blur readback before Publish**: Use `set_controlled_input_and_readback()` — write via native prototype setter, trigger `input`/`change`/`Enter`, blur to commit, then assert `radioChecked === true && dtValue === target`. Abort immediately on any mismatch.
6. **Hidden-tab `innerText` fallback**: In occluded background Chrome windows (`display:none` dropdowns), `el.innerText` returns `""` per HTML spec; always use `(el.innerText || el.textContent)`.

## Quick Drop-In Snippet

```python
from tools.silent_browser_upload import (
    PendingUnlockQueue,
    inject_file_to_input,
    install_file_click_interceptor,
    is_macos_screen_locked,
    restore_file_click_interceptor,
    set_controlled_input_and_readback,
)

queue = PendingUnlockQueue("./data/pending_unlock.json")
if is_macos_screen_locked():
    queue.enqueue("post:EP05", {"title": "EP05", "schedule": "2026-12-11 20:30"})
    raise SystemExit(0)

install_file_click_interceptor(wid, tid, include_iframes=True)
try:
    inject_file_to_input(wid, tid, "./video.mp4", 'document.querySelector("input[type=file]")')
    set_controlled_input_and_readback(wid, tid, 'document.querySelector("input[placeholder*=日期]")', "2026-12-11 20:30")
finally:
    restore_file_click_interceptor(wid, tid)
```
