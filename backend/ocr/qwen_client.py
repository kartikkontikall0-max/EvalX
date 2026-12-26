"""Managed Qwen3-VL-2B local CPU server client with repetition-loop abort & RSS stabilization.

Features:
  1. Repetition penalties (repeat_penalty + gentle DRY sampling) + real-time streaming SSE
     n-gram / [UNCLEAR] / consecutive-line loop detector to abort runaway loops immediately.
  2. Bounded CPU memory on 16 GB Windows laptops via `-np 1 -c 3072 --cache-ram 0
     --no-cache-idle-slots --slots --slot-save-path`, explicit `/slots/0?action=erase` after
     each region, RSS threshold monitor, and clean shutdown when finished.
  3. Zero hard dependency on `psutil` (uses Windows psapi/kernel32 fallback if psutil absent).
"""

from collections import Counter
import base64
import ctypes
import ctypes.wintypes
import gc
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
from typing import Any, Dict, Optional, Tuple

import cv2
import numpy as np

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None

_QWEN_EXEC_LOCK = threading.Lock()


def get_process_rss_mb(pid: int) -> float:
    """Measure RSS (WorkingSetSize) in MB without requiring external psutil package."""
    if pid <= 0:
        return 0.0
    if psutil is not None:
        try:
            return round(psutil.Process(pid).memory_info().rss / (1024 * 1024), 1)
        except Exception:
            pass
    if os.name == "nt":
        try:
            class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", ctypes.wintypes.DWORD),
                    ("PageFaultCount", ctypes.wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            k32 = ctypes.windll.kernel32
            psapi = ctypes.windll.psapi
            handle = k32.OpenProcess(0x0400 | 0x0010, False, pid)
            if handle:
                try:
                    pmc = PROCESS_MEMORY_COUNTERS()
                    pmc.cb = ctypes.sizeof(pmc)
                    if psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
                        return round(pmc.WorkingSetSize / (1024 * 1024), 1)
                finally:
                    k32.CloseHandle(handle)
        except Exception:
            pass
    return 0.0


def _pick_free_local_port(preferred_port: int) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", preferred_port)) != 0:
            return preferred_port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _takewhile_eq(it, target):
    for x in it:
        if x == target:
            yield x
        else:
            break


def detect_repetition_loop(text: str) -> Tuple[bool, Optional[str]]:
    """
    Detect runaway generation loops early during streaming without rejecting authentic domain prose:
      - >= 3 consecutive [UNCLEAR] lines, or >= 5 [UNCLEAR] markers in trailing 700 chars
      - >= 5 consecutive identical lines (e.g., Datanode x5+)
      - >= 3 identical non-trivial lines (>= 24 chars)
      - trailing word 4-gram repeating >= 4 times, or 5-gram repeating >= 3 times
      - single line repeating the same word >= 5 consecutive times
    """
    if not text or len(text) < 35:
        return False, None

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    unc_tail = 0
    for ln in reversed(lines):
        if "[unclear]" in ln.lower() and len(re.sub(r"^\s*\d+[.)]?\s*", "", ln)) <= 22:
            unc_tail += 1
        else:
            break
    if unc_tail >= 3:
        return True, f"repeated_unclear_sequence(x{unc_tail})"

    tail_unc_count = len(re.findall(r"\[unclear\]", text[-700:], flags=re.IGNORECASE))
    if tail_unc_count >= 5:
        return True, f"dense_unclear_loop(x{tail_unc_count})"

    if len(lines) >= 5:
        tail = lines[-1]
        consec = sum(1 for _ in _takewhile_eq(reversed(lines), tail))
        if consec >= 5:
            return True, f"consecutive_identical_line({tail!r} x{consec})"

    # Single-line consecutive word repetition (e.g. "DataNode DataNode DataNode DataNode DataNode")
    if lines:
        last_toks = [w.lower() for w in re.findall(r"[A-Za-z0-9_]+", lines[-1])]
        if len(last_toks) >= 5:
            run = 1
            for i in range(1, len(last_toks)):
                if last_toks[i] == last_toks[i - 1]:
                    run += 1
                    if run >= 5:
                        return True, f"inline_repeated_token({last_toks[i]!r} x{run})"
                else:
                    run = 1

    subst = [ln for ln in lines if len(ln) >= 24]
    if subst:
        top_ln, cnt = Counter(subst).most_common(1)[0]
        if cnt >= 3:
            return True, f"repeated_sentence_or_paragraph(x{cnt}: {top_ln[:45]!r})"

    recent_words = text[-900:].split()
    if len(recent_words) >= 14:
        grams4 = [" ".join(recent_words[i : i + 4]) for i in range(len(recent_words) - 3)]
        top_g4, gcnt4 = Counter(grams4).most_common(1)[0]
        if gcnt4 >= 4:
            return True, f"repeated_4gram(x{gcnt4}: {top_g4!r})"
    if len(recent_words) >= 16:
        grams5 = [" ".join(recent_words[i : i + 5]) for i in range(len(recent_words) - 4)]
        top_g5, gcnt5 = Counter(grams5).most_common(1)[0]
        if gcnt5 >= 3:
            return True, f"repeated_5gram(x{gcnt5}: {top_g5!r})"

    return False, None


class QwenLocalClient:
    def __init__(
        self,
        llama_server_exe: str,
        model_gguf: str,
        mmproj_gguf: str,
        port: int = 8095,
        threads: int = 6,
        ctx_size: int = 3072,
        image_max_tokens: int = 768,
        max_tokens: int = 768,
        request_timeout_s: float = 50.0,
        max_rss_mb: float = 3200.0,
        repeat_penalty: float = 1.10,
        repeat_last_n: int = 96,
        dry_multiplier: float = 0.60,
        dry_base: float = 1.75,
        dry_allowed_length: int = 4,
        dry_penalty_last_n: int = 128,
        log_path: Optional[str] = None,
        slot_save_path: Optional[str] = None,
    ):
        self.llama_exe = llama_server_exe
        self.model_gguf = model_gguf
        self.mmproj_gguf = mmproj_gguf
        self.preferred_port = port
        self.port = port
        self.threads = threads
        self.ctx_size = ctx_size
        self.image_max_tokens = image_max_tokens
        self.max_tokens = max_tokens
        self.request_timeout_s = request_timeout_s
        self.max_rss_mb = max_rss_mb
        self.repeat_penalty = repeat_penalty
        self.repeat_last_n = repeat_last_n
        self.dry_multiplier = dry_multiplier
        self.dry_base = dry_base
        self.dry_allowed_length = dry_allowed_length
        self.dry_penalty_last_n = dry_penalty_last_n
        self.log_path = log_path
        self.slot_save_path = slot_save_path

        self._proc: Optional[subprocess.Popen] = None
        self._log_f = None
        self._temp_slot_dir: Optional[str] = None
        self.restarts = 0
        self.slot_erases = 0

    def start(self) -> float:
        if self._proc is not None and self._proc.poll() is None:
            return 0.0
        self.port = _pick_free_local_port(self.preferred_port)
        slot_dir = self.slot_save_path
        if not slot_dir:
            self._temp_slot_dir = tempfile.mkdtemp(prefix="evalx_slots_")
            slot_dir = self._temp_slot_dir
        else:
            os.makedirs(slot_dir, exist_ok=True)

        cmd = [
            self.llama_exe,
            "-m", self.model_gguf,
            "--mmproj", self.mmproj_gguf,
            "--host", "127.0.0.1",
            "--port", str(self.port),
            "-np", "1",
            "-c", str(self.ctx_size),
            "-t", str(self.threads),
            "--image-max-tokens", str(self.image_max_tokens),
            "--cache-ram", "0",
            "--no-cache-idle-slots",
            "--slots",
            "--slot-save-path", slot_dir,
            "--repeat-penalty", str(self.repeat_penalty),
            "--repeat-last-n", str(self.repeat_last_n),
            "--dry-multiplier", str(self.dry_multiplier),
            "--dry-base", str(self.dry_base),
            "--dry-allowed-length", str(self.dry_allowed_length),
            "--dry-penalty-last-n", str(self.dry_penalty_last_n),
            "--dry-sequence-breaker", "none",
            "-ngl", "0",
        ]
        if self.log_path:
            os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
            self._log_f = open(self.log_path, "a", encoding="utf-8")
            stdout_dst = self._log_f
        else:
            stdout_dst = subprocess.DEVNULL

        t0 = time.perf_counter()
        self._proc = subprocess.Popen(cmd, stdout=stdout_dst, stderr=subprocess.STDOUT)
        deadline = time.perf_counter() + 120.0
        while time.perf_counter() < deadline:
            if self._proc.poll() is not None:
                raise RuntimeError("llama-server exited prematurely")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=2) as r:
                    if r.status == 200:
                        return round(time.perf_counter() - t0, 3)
            except Exception:
                time.sleep(0.5)
        self.stop()
        raise RuntimeError("llama-server readiness timeout")

    def stop(self):
        if self._proc is not None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=8)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            self._proc = None
        if self._log_f is not None:
            try:
                self._log_f.close()
            except Exception:
                pass
            self._log_f = None
        if self._temp_slot_dir is not None:
            shutil.rmtree(self._temp_slot_dir, ignore_errors=True)
            self._temp_slot_dir = None

    def rss_mb(self) -> float:
        if self._proc is None or self._proc.poll() is not None:
            return 0.0
        return get_process_rss_mb(self._proc.pid)

    def erase_slot(self) -> bool:
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{self.port}/slots/0?action=erase",
                data=b"",
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as r:
                ok = r.status == 200
            if ok:
                self.slot_erases += 1
            return ok
        except Exception:
            return False

    def ensure_rss_healthy(self) -> bool:
        rss = self.rss_mb()
        if rss > self.max_rss_mb:
            self.stop()
            self.start()
            self.restarts += 1
            return True
        return False

    @staticmethod
    def _encode_bgr(img_bgr: np.ndarray, max_edge: int = 1600) -> Tuple[str, Dict[str, Any]]:
        oh, ow = img_bgr.shape[:2]
        im = img_bgr
        resized = False
        if max(oh, ow) > max_edge:
            sc = max_edge / float(max(oh, ow))
            im = cv2.resize(im, (int(ow * sc), int(oh * sc)), interpolation=cv2.INTER_AREA)
            resized = True
        nh, nw = im.shape[:2]
        ok, buf = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 92])
        if not ok:
            raise RuntimeError("Failed to encode JPEG for Qwen inference")
        b64 = base64.b64encode(buf.tobytes()).decode("ascii")
        del buf
        return f"data:image/jpeg;base64,{b64}", {"orig_wh": [ow, oh], "sent_wh": [nw, nh], "resized": resized}

    def transcribe_region(self, img_bgr: np.ndarray, prompt: str) -> Dict[str, Any]:
        """Stream tokens locally so repetition loops and timeouts abort immediately."""
        self.start()
        self.ensure_rss_healthy()

        data_url, img_meta = self._encode_bgr(img_bgr)
        payload = {
            "model": "qwen3-vl-2b-instruct",
            "temperature": 0.0,
            "max_tokens": self.max_tokens,
            "repeat_penalty": self.repeat_penalty,
            "repeat_last_n": self.repeat_last_n,
            "dry_multiplier": self.dry_multiplier,
            "dry_base": self.dry_base,
            "dry_allowed_length": self.dry_allowed_length,
            "dry_penalty_last_n": self.dry_penalty_last_n,
            "stream": True,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                }
            ],
        }
        del data_url

        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        del payload

        t0 = time.perf_counter()
        chunks = []
        loop_detected = False
        loop_reason = None
        timed_out = False
        tok_count = 0

        try:
            with urllib.request.urlopen(req, timeout=self.request_timeout_s) as resp:
                for raw_line in resp:
                    if (time.perf_counter() - t0) > self.request_timeout_s:
                        timed_out = True
                        loop_reason = loop_reason or f"request_timeout({self.request_timeout_s:.0f}s)"
                        break
                    line = raw_line.decode("utf-8", "replace").strip()
                    if not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        evt = json.loads(data_str)
                    except Exception:
                        continue
                    delta = (evt.get("choices") or [{}])[0].get("delta", {})
                    piece = delta.get("content") or ""
                    if piece:
                        chunks.append(piece)
                        tok_count += 1
                        if tok_count >= 24 and tok_count % 6 == 0:
                            cur_text = "".join(chunks)
                            is_loop, reason = detect_repetition_loop(cur_text)
                            if is_loop:
                                loop_detected = True
                                loop_reason = reason
                                break
        except Exception as exc:
            timed_out = True
            loop_reason = f"request_error:{exc}"

        elapsed = round(time.perf_counter() - t0, 3)
        raw_text = "".join(chunks).strip()
        if not loop_detected and raw_text:
            is_loop, r2 = detect_repetition_loop(raw_text)
            if is_loop:
                loop_detected = True
                loop_reason = r2

        erased = self.erase_slot()
        gc.collect()
        rss_after = self.rss_mb()

        return {
            "text": raw_text,
            "elapsed_s": elapsed,
            "approx_stream_chunks": tok_count,
            "loop_detected": loop_detected,
            "timed_out": timed_out,
            "abort_reason": loop_reason,
            "slot_erased": erased,
            "rss_after_mb": rss_after,
            "image_meta": img_meta,
        }


def get_qwen_execution_lock() -> threading.Lock:
    """Serialize Qwen server lifecycles so 16 GB RAM CPU hosts run at most one server at a time."""
    return _QWEN_EXEC_LOCK
