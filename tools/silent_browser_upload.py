#!/usr/bin/env python3
"""Zero-OAuth, zero-NSOpenPanel silent browser upload & scheduling primitives (macOS + Chrome).

Pure Python standard library (zero third-party dependencies).
Designed for reliable multi-platform web automation without Playwright/OAuth overhead:
  1. PIT-025 macOS Screen-Lock Pre-Gate (`is_macos_screen_locked`): prevents driving
     Chrome while locked (when WindowServer freezes `rAF=0` and tabs silently time out).
  2. Atomic `PendingUnlockQueue`: `fcntl.flock`-protected idempotent JSON queue so
     locked-screen cron runs abort cleanly with zero fake ledgers and replay on unlock.
  3. Zero-Focus Background Chrome AppleScript Bridge (`osa` / `eval_js_tab` / `open_bg_tab_in_window`):
     passes arbitrary JS over `osascript -` stdin (no ARG_MAX shell limits) and reuses a
     background tab pool (`about:blank#bg-pool`) without stealing active window focus.
  4. `NSOpenPanel` Click Interceptor (`install_file_click_interceptor`): temporarily overrides
     `HTMLInputElement.prototype.click` for `type === "file"` so clicking upload buttons
     never pops a blocking macOS system file dialog.
  5. Chunked `DataTransfer` File Injector (`inject_file_to_input`): streams any local video
     or image in 2 MiB base64 chunks into memory and dispatches native `File + DataTransfer`
     events (supports Shadow DOM & sandboxed iframes via `input.ownerDocument.defaultView`).
  6. Controlled Input Setter + Mandatory Readback Guard (`set_controlled_input_and_readback`):
     writes React / Semi Design / Polymer controlled inputs via native prototype value setter,
     blurs to commit, and aborts immediately if readback does not exactly match target.
"""

from __future__ import annotations

import base64
import datetime
import fcntl
import json
import mimetypes
import os
import plistlib
import re
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# 1. PIT-025 macOS Screen-Lock Pre-Gate & Atomic Pending-Unlock Queue
# ---------------------------------------------------------------------------

def is_macos_screen_locked() -> bool:
    """Detect whether macOS WindowServer is currently locked (`CGSSessionScreenIsLocked`).

    Supports `SILENT_UPLOAD_FORCE_LOCKED=1|0` for deterministic unit tests.
    """
    forced = os.environ.get("SILENT_UPLOAD_FORCE_LOCKED", "").strip().lower()
    if forced in ("1", "true", "yes"):
        return True
    if forced in ("0", "false", "no"):
        return False
    if sys.platform != "darwin":
        return False
    try:
        proc = subprocess.run(
            ["ioreg", "-n", "Root", "-d1", "-a"],
            capture_output=True,
            timeout=5.0,
            check=False,
        )
        raw = proc.stdout or b""
        if raw:
            try:
                pl = plistlib.loads(raw)

                def _find_lock(node: Any) -> Optional[bool]:
                    if isinstance(node, dict):
                        if "CGSSessionScreenIsLocked" in node:
                            return bool(node["CGSSessionScreenIsLocked"])
                        for v in node.values():
                            r = _find_lock(v)
                            if r is not None:
                                return r
                    elif isinstance(node, list):
                        for item in node:
                            r = _find_lock(item)
                            if r is not None:
                                return r
                    return None

                found = _find_lock(pl)
                if found is not None:
                    return found
            except Exception:
                pass
            txt = raw.decode("utf-8", errors="ignore")
            m = re.search(r"<key>CGSSessionScreenIsLocked</key>\s*<(true|false)\s*/>", txt, re.I)
            if m:
                return m.group(1).lower() == "true"
    except Exception:
        pass
    return False


class PendingUnlockQueue:
    """`fcntl.flock`-protected idempotent queue for jobs deferred by screen lock."""

    def __init__(self, queue_path: str) -> None:
        self.queue_path = queue_path
        self.lock_path = queue_path + ".lock"

    def _read_unlocked(self) -> Dict[str, Any]:
        if not os.path.exists(self.queue_path):
            return {"updated_at": "", "items": []}
        try:
            with open(self.queue_path, encoding="utf-8") as f:
                doc = json.load(f)
            if isinstance(doc, dict) and isinstance(doc.get("items"), list):
                return doc
        except Exception:
            pass
        return {"updated_at": "", "items": []}

    def _write_atomic(self, doc: Dict[str, Any]) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(self.queue_path)), exist_ok=True)
        tmp = self.queue_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.queue_path)

    def enqueue(self, key: str, payload: Dict[str, Any], reason: str = "PIT-025: CGSSessionScreenIsLocked=True") -> Dict[str, Any]:
        """Idempotently register or increment a pending-unlock job."""
        os.makedirs(os.path.dirname(os.path.abspath(self.lock_path)), exist_ok=True)
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(self.lock_path, "w", encoding="utf-8") as lf:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
            try:
                doc = self._read_unlocked()
                items: List[Dict[str, Any]] = doc["items"]
                for existing in items:
                    if existing.get("key") == key and existing.get("status") == "pending_unlock":
                        existing.update({k: v for k, v in payload.items() if v is not None})
                        existing["updated_at"] = now_str
                        existing["blocked_count"] = int(existing.get("blocked_count") or 1) + 1
                        doc["updated_at"] = now_str
                        self._write_atomic(doc)
                        return existing
                entry = {
                    "key": key,
                    **payload,
                    "status": "pending_unlock",
                    "reason": reason,
                    "blocked_count": 1,
                    "enqueued_at": now_str,
                    "updated_at": now_str,
                    "flushed_at": "",
                }
                items.append(entry)
                doc["updated_at"] = now_str
                self._write_atomic(doc)
                return entry
            finally:
                fcntl.flock(lf.fileno(), fcntl.LOCK_UN)

    def list_pending(self) -> List[Dict[str, Any]]:
        return [it for it in self._read_unlocked()["items"] if it.get("status") == "pending_unlock"]

    def mark_flushed(self, key: str, result_summary: Optional[Dict[str, Any]] = None) -> bool:
        if not os.path.exists(self.queue_path):
            return False
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(self.lock_path, "w", encoding="utf-8") as lf:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
            try:
                doc = self._read_unlocked()
                changed = False
                for it in doc["items"]:
                    if it.get("key") == key and it.get("status") == "pending_unlock":
                        it["status"] = "flushed"
                        it["flushed_at"] = now_str
                        it["updated_at"] = now_str
                        if result_summary:
                            it["result"] = result_summary
                        changed = True
                if changed:
                    doc["updated_at"] = now_str
                    self._write_atomic(doc)
                return changed
            finally:
                fcntl.flock(lf.fileno(), fcntl.LOCK_UN)


# ---------------------------------------------------------------------------
# 2. Zero-Focus Chrome AppleScript Bridge (stdin `osascript -`)
# ---------------------------------------------------------------------------

def osa(script: str, timeout: float = 45.0) -> str:
    """Execute AppleScript via stdin to bypass shell ARG_MAX limits."""
    proc = subprocess.run(
        ["osascript", "-"],
        input=script,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"osascript failed ({proc.returncode}): {proc.stderr.strip()}")
    return proc.stdout.strip()


def _as_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "")


def eval_js_tab(wid: int, tid: int, js: str, timeout: float = 45.0) -> str:
    """Evaluate JavaScript inside a specific Chrome `(window_id, tab_id)` without activating Chrome."""
    esc = _as_escape(js)
    return osa(
        f'tell application "Google Chrome" to execute tab id {tid} of window id {wid} javascript "{esc}"',
        timeout=timeout,
    )


def eval_json_tab(wid: int, tid: int, js: str, timeout: float = 45.0) -> Any:
    """Evaluate JS returning `JSON.stringify(...)` and parse into Python object."""
    raw = eval_js_tab(wid, tid, js, timeout=timeout)
    if not raw or raw == "missing value":
        return None
    try:
        return json.loads(raw)
    except Exception:
        return raw


def open_bg_tab_in_window(wid: int, url: str, pool_tag: str = "about:blank#bg-pool") -> int:
    """Open or reuse a pooled background tab in Chrome without stealing active focus."""
    esc_url = _as_escape(url)
    esc_pool = _as_escape(pool_tag)
    tid_s = osa(f'''
set frontBundle to ""
try
  tell application "System Events"
    set frontBundle to bundle identifier of first application process whose frontmost is true
  end tell
end try
tell application "Google Chrome"
  tell window id {wid}
    set origIdx to active tab index
    repeat with t in tabs
      if (URL of t) is "{esc_pool}" then
        set URL of t to "{esc_url}"
        return (id of t) as text
      end if
    end repeat
    set newTab to make new tab at end of tabs with properties {{URL:"{esc_url}"}}
    set active tab index to origIdx
    set newTid to id of newTab
  end tell
end tell
if frontBundle is not "" and frontBundle is not "com.google.Chrome" then
  try
    tell application id frontBundle to activate
  end try
end if
return newTid as text''')
    return int(tid_s)


def close_tab_silent(wid: int, tid: int, pool_tag: str = "about:blank#bg-pool") -> None:
    """Clear `onbeforeunload` and recycle background tab into the silent pool."""
    try:
        eval_js_tab(wid, tid, 'try { window.onbeforeunload = null; } catch (e) {} "ok";', timeout=2.5)
    except Exception:
        pass
    try:
        esc_pool = _as_escape(pool_tag)
        osa(f'''tell application "Google Chrome"
  tell window id {wid}
    if (id of active tab) = {tid} then
      close tab id {tid}
    else
      set URL of tab id {tid} to "{esc_pool}"
    end if
  end tell
end tell''', timeout=5.0)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# 3. NSOpenPanel Click Interceptor + Chunked DataTransfer + Readback Guard
# ---------------------------------------------------------------------------

def build_click_interceptor_js(include_iframes: bool = True) -> str:
    """Return JS snippet that intercepts `HTMLInputElement.prototype.click` for file inputs."""
    return r"""(() => {
      const patchWin = (w) => {
        if (!w || !w.HTMLInputElement || w.__origFileInputClick) return;
        w.__origFileInputClick = w.HTMLInputElement.prototype.click;
        w.HTMLInputElement.prototype.click = function() {
          if (this && this.type === "file") {
            w.__lastBlockedFileInput = this;
            return;
          }
          return w.__origFileInputClick.apply(this, arguments);
        };
      };
      patchWin(window);
      if (""" + ("true" if include_iframes else "false") + r""") {
        for (const f of document.querySelectorAll("iframe")) {
          try { if (f.contentWindow) patchWin(f.contentWindow); } catch (e) {}
        }
      }
      return "ok";
    })()"""


def install_file_click_interceptor(wid: int, tid: int, include_iframes: bool = True) -> None:
    """Block macOS `NSOpenPanel` from popping when automated code clicks upload triggers."""
    eval_js_tab(wid, tid, build_click_interceptor_js(include_iframes=include_iframes))


def restore_file_click_interceptor(wid: int, tid: int) -> None:
    """Restore original `HTMLInputElement.prototype.click` on window and accessible iframes."""
    eval_js_tab(wid, tid, r"""(() => {
      const restoreWin = (w) => {
        if (w && w.__origFileInputClick) {
          w.HTMLInputElement.prototype.click = w.__origFileInputClick;
          delete w.__origFileInputClick;
        }
      };
      restoreWin(window);
      for (const f of document.querySelectorAll("iframe")) {
        try { if (f.contentWindow) restoreWin(f.contentWindow); } catch (e) {}
      }
      return "ok";
    })()""")


def inject_file_to_input(
    wid: int,
    tid: int,
    file_path: str,
    find_input_js: str,
    mime_type: Optional[str] = None,
    chunk_bytes: int = 2 * 1024 * 1024,
) -> Dict[str, Any]:
    """Stream any local file in 2 MiB chunks and inject into `<input type='file'>` via DataTransfer."""
    if not os.path.exists(file_path):
        raise FileNotFoundError(file_path)
    filename = os.path.basename(file_path)
    mime = mime_type or mimetypes.guess_type(filename)[0] or "application/octet-stream"
    total = os.path.getsize(file_path)

    eval_js_tab(wid, tid, 'window.__silentUploadChunks = []; "ok";')
    sent = 0
    with open(file_path, "rb") as f:
        while True:
            buf = f.read(chunk_bytes)
            if not buf:
                break
            b64 = base64.b64encode(buf).decode("ascii")
            eval_js_tab(wid, tid, f'window.__silentUploadChunks.push("{b64}"); window.__silentUploadChunks.length;')
            sent += len(buf)

    assemble_js = f"""(() => {{
      try {{
        const input = ({find_input_js});
        if (!input) {{
          window.__silentUploadChunks = [];
          return JSON.stringify({{ok: false, error: "file input not found"}});
        }}
        const parts = (window.__silentUploadChunks || []).map(b64 => {{
          const bin = atob(b64);
          const arr = new Uint8Array(bin.length);
          for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
          return arr;
        }});
        window.__silentUploadChunks = [];
        const win = (input.ownerDocument && input.ownerDocument.defaultView) || window;
        const file = new win.File(parts, {json.dumps(filename)}, {{type: {json.dumps(mime)}, lastModified: Date.now()}});
        const dt = new win.DataTransfer();
        dt.items.add(file);
        input.files = dt.files;
        input.dispatchEvent(new win.Event("input", {{bubbles: true, composed: true}}));
        input.dispatchEvent(new win.Event("change", {{bubbles: true, composed: true}}));
        return JSON.stringify({{ok: true, name: file.name, size: file.size, type: file.type}});
      }} catch (e) {{
        window.__silentUploadChunks = [];
        return JSON.stringify({{ok: false, error: String(e)}});
      }}
    }})()"""
    res = eval_json_tab(wid, tid, assemble_js, timeout=90.0)
    if not isinstance(res, dict) or not res.get("ok"):
        raise RuntimeError(f"Silent file injection failed ({filename}, {sent}/{total}B): {res}")
    return res


def set_controlled_input_and_readback(
    wid: int,
    tid: int,
    find_input_js: str,
    target_value: str,
    press_enter: bool = True,
) -> str:
    """Write a React / Semi Design controlled `<input>` and assert post-blur readback matches."""
    js = f"""(() => {{
      const inp = ({find_input_js});
      if (!inp) return JSON.stringify({{ok: false, error: "input not found"}});
      const win = (inp.ownerDocument && inp.ownerDocument.defaultView) || window;
      inp.focus();
      const setter = Object.getOwnPropertyDescriptor(win.HTMLInputElement.prototype, "value").set;
      setter.call(inp, {json.dumps(target_value, ensure_ascii=False)});
      inp.dispatchEvent(new win.Event("input", {{bubbles: true}}));
      inp.dispatchEvent(new win.Event("change", {{bubbles: true}}));
      if ({'true' if press_enter else 'false'}) {{
        inp.dispatchEvent(new win.KeyboardEvent("keydown", {{key: "Enter", code: "Enter", keyCode: 13, bubbles: true}}));
        inp.dispatchEvent(new win.KeyboardEvent("keyup", {{key: "Enter", code: "Enter", keyCode: 13, bubbles: true}}));
      }}
      inp.blur();
      return JSON.stringify({{ok: true, value: inp.value}});
    }})()"""
    res = eval_json_tab(wid, tid, js)
    if not (isinstance(res, dict) and res.get("ok")):
        raise RuntimeError(f"Failed setting controlled input: {res}")
    time.sleep(0.4)
    rb = eval_json_tab(wid, tid, f'JSON.stringify({{value: (({find_input_js})?.value || "").trim()}})')
    actual = (rb or {}).get("value", "") if isinstance(rb, dict) else ""
    if actual != target_value.strip():
        raise RuntimeError(
            f"Readback guard aborted! Page value {actual!r} != target {target_value.strip()!r}. "
            "Refusing to click Publish to avoid accidental immediate publish."
        )
    return actual
