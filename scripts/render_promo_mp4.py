"""Frame-perfect 60-second 1080p Apple-style MP4 renderer for verity (/promo).

Renders 16:9 (1920x1080) and 9:16 (1080x1920) MP4 videos with a synthesized
minimalist stereo soundtrack using headless Chromium CDP + ffmpeg.
"""

from __future__ import annotations

import asyncio
import base64
import functools
import http.server
import json
import os
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

import httpx
import numpy as np
import websockets

REPO_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_OUT = (
    REPO_ROOT / "frontend" / ".next-replay"
    if (REPO_ROOT / "frontend" / ".next-replay" / "promo.html").exists()
    else REPO_ROOT / "frontend" / "out"
)
EXPORT_DIR = REPO_ROOT / "promo_exports"

FPS = 24
DURATION_SEC = 60.0
TOTAL_FRAMES = int(FPS * DURATION_SEC)

BROWSER_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
]


def find_browser() -> str:
    for path in BROWSER_CANDIDATES:
        if os.path.exists(path):
            return path
    raise FileNotFoundError("No Chromium-based browser (Chrome/Edge/Brave) found.")


def synthesize_soundtrack(wav_path: Path, duration: float = DURATION_SEC, sr: int = 48000) -> None:
    """Synthesize a clean, warm 60-second minimalist Apple-style stereo WAV soundtrack."""
    n_samples = int(duration * sr)
    left = np.zeros(n_samples, dtype=np.float64)
    right = np.zeros(n_samples, dtype=np.float64)

    def add_note(
        start_s: float,
        freq: float,
        dur_s: float,
        amp: float = 0.085,
        pan: float = 0.0,
        warm: bool = True,
    ) -> None:
        i0 = int(start_s * sr)
        length = int(dur_s * sr)
        if i0 >= n_samples or length <= 0:
            return
        i1 = min(n_samples, i0 + length)
        actual_len = i1 - i0
        t = np.arange(actual_len, dtype=np.float64) / sr

        attack = np.minimum(1.0, t / 0.02)
        decay = np.exp(-t * (3.1 / max(0.25, dur_s)))
        env = attack * decay

        sig = np.sin(2.0 * np.pi * freq * t)
        if warm:
            sig += 0.26 * np.sin(2.0 * np.pi * (freq * 2.0) * t) * np.exp(-t * 5.0)
            sig += 0.07 * np.sin(2.0 * np.pi * (freq * 3.0) * t) * np.exp(-t * 8.0)
        sig = sig * env * amp

        l_gain = np.sqrt(0.5 * (1.0 - pan))
        r_gain = np.sqrt(0.5 * (1.0 + pan))
        left[i0:i1] += sig * l_gain
        right[i0:i1] += sig * r_gain

    def add_chord(start_s: float, freqs: list[float], dur_s: float, amp: float = 0.052) -> None:
        pans = np.linspace(-0.3, 0.3, len(freqs)) if len(freqs) > 1 else [0.0]
        for idx, (f, p) in enumerate(zip(freqs, pans)):
            add_note(start_s + idx * 0.035, f, dur_s, amp=amp, pan=float(p), warm=True)

    # Gentle minimalist ambient pulse across middle demo acts
    for beat_t in np.arange(6.5, 53.5, 2.0):
        base_f = 110.0 if (int(beat_t) % 8 < 4) else 98.0
        add_note(float(beat_t), base_f, 1.5, amp=0.032, pan=0.0, warm=False)

    # Act 1 (0-6s): Kinetic Problem Hook
    add_note(0.28, 220.00, 0.48, amp=0.10, pan=-0.16)
    add_note(1.12, 261.63, 0.48, amp=0.10, pan=0.16)
    add_note(1.96, 293.66, 0.48, amp=0.10, pan=-0.12)
    add_note(2.82, 329.63, 0.55, amp=0.11, pan=0.12)
    add_chord(3.90, [261.63, 392.00, 493.88, 587.33], 2.0, amp=0.072)

    # Act 2 (6-11.5s): Handwritten verity Reveal
    add_chord(6.25, [220.00, 329.63, 415.30, 523.25], 3.8, amp=0.068)
    add_note(7.78, 880.00, 0.90, amp=0.045, pan=0.22)
    add_note(8.90, 659.25, 1.10, amp=0.042, pan=-0.18)

    # Act 3 (11.5-20s): Workspace & Multimodal Drop
    add_chord(11.65, [261.63, 329.63, 392.00], 2.2, amp=0.055)
    add_note(12.95, 440.00, 0.45, amp=0.085, pan=-0.26)
    add_note(13.75, 523.25, 0.45, amp=0.085, pan=0.26)
    add_note(14.55, 587.33, 0.45, amp=0.085, pan=-0.22)
    add_note(15.35, 659.25, 0.70, amp=0.09, pan=0.22)
    add_chord(16.35, [293.66, 440.00, 587.33], 2.8, amp=0.055)

    # Act 4 (20-31s): Typing Question + Contradiction Catch
    for i in range(10):
        add_note(20.35 + i * 0.22, 680.0 + (i % 3) * 40.0, 0.06, amp=0.022, pan=0.0, warm=False)
    add_note(22.80, 523.25, 0.50, amp=0.085, pan=0.0)
    add_note(23.35, 440.00, 0.55, amp=0.065, pan=-0.2)
    add_chord(24.95, [293.66, 440.00, 523.25], 1.8, amp=0.075)
    add_note(26.05, 392.00, 0.70, amp=0.06, pan=-0.3)
    add_note(26.50, 466.16, 0.70, amp=0.06, pan=0.3)
    add_note(27.25, 587.33, 1.45, amp=0.072, pan=0.0)
    add_note(28.90, 783.99, 0.90, amp=0.055, pan=0.2)

    # Act 5 (31-40s): Practice Quiz -> 3D Flashcard Flip
    add_chord(31.20, [261.63, 329.63, 392.00], 1.8, amp=0.055)
    add_note(32.98, 659.25, 0.65, amp=0.088, pan=0.0)
    add_note(33.45, 783.99, 0.85, amp=0.06, pan=0.2)
    add_note(35.35, 523.25, 0.55, amp=0.07, pan=-0.15)
    add_chord(36.75, [329.63, 493.88, 659.25], 2.0, amp=0.065)
    add_note(38.10, 783.99, 0.80, amp=0.055, pan=0.18)

    # Act 6 (40-48s): Study Sheet + Writing Studio Polish
    add_chord(40.25, [246.94, 329.63, 493.88], 2.2, amp=0.055)
    add_note(41.45, 659.25, 0.60, amp=0.06, pan=-0.2)
    add_note(42.35, 523.25, 0.65, amp=0.075, pan=0.2)
    add_chord(44.15, [261.63, 392.00, 523.25, 659.25], 2.9, amp=0.068)

    # Act 7 (48-54.5s): Measured Benchmarks
    add_note(48.65, 329.63, 0.60, amp=0.085, pan=-0.25)
    add_note(49.20, 392.00, 0.60, amp=0.085, pan=-0.08)
    add_note(49.75, 493.88, 0.60, amp=0.085, pan=0.08)
    add_note(50.30, 587.33, 0.90, amp=0.09, pan=0.25)
    add_chord(50.85, [220.00, 329.63, 440.00, 554.37], 2.8, amp=0.06)

    # Act 8 (54.5-60s): Keynote Finale Resolving Chord
    add_chord(54.85, [196.00, 293.66, 392.00, 493.88, 587.33], 4.8, amp=0.068)
    add_note(56.30, 880.00, 1.20, amp=0.045, pan=0.2)

    # Smooth fade-out on final 1.2s
    fade_len = int(1.2 * sr)
    fade_curve = np.linspace(1.0, 0.0, fade_len)
    left[-fade_len:] *= fade_curve
    right[-fade_len:] *= fade_curve

    peak = max(float(np.max(np.abs(left))), float(np.max(np.abs(right))), 1e-6)
    scale = min(0.84 / peak, 1.0)
    stereo = np.stack([left * scale, right * scale], axis=1)
    pcm = np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16)

    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass


def start_static_server(directory: Path) -> tuple[socketserver.TCPServer, int]:
    handler = functools.partial(_QuietHandler, directory=str(directory))
    server = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port


async def render_variant(
    *,
    browser_exe: str,
    url: str,
    css_width: int,
    css_height: int,
    scale: float,
    wav_path: Path,
    out_mp4: Path,
    debug_port: int,
    test_only: bool = False,
) -> None:
    user_data_dir = tempfile.mkdtemp(prefix="verity_cdp_")
    chrome_proc = subprocess.Popen(
        [
            browser_exe,
            "--headless=new",
            "--disable-gpu-sandbox",
            f"--remote-debugging-port={debug_port}",
            f"--user-data-dir={user_data_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            "--hide-scrollbars",
            "--disable-background-timer-throttling",
            "--disable-renderer-backgrounding",
            "--disable-backgrounding-occluded-windows",
            f"--window-size={css_width},{css_height}",
            url,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    ffmpeg_proc: subprocess.Popen[bytes] | None = None
    try:
        ws_url = ""
        for _ in range(50):
            try:
                resp = httpx.get(f"http://127.0.0.1:{debug_port}/json", timeout=1.0)
                targets = resp.json()
                page = next((t for t in targets if t.get("type") == "page"), None)
                if page and page.get("webSocketDebuggerUrl"):
                    ws_url = page["webSocketDebuggerUrl"]
                    break
            except Exception:
                pass
            await asyncio.sleep(0.2)

        if not ws_url:
            raise RuntimeError("Could not connect to headless Chrome DevTools Protocol.")

        async with websockets.connect(ws_url, max_size=50 * 1024 * 1024) as ws:
            msg_id = 0

            async def cdp(method: str, params: dict | None = None, timeout: float = 12.0) -> dict:
                nonlocal msg_id
                msg_id += 1
                req = {"id": msg_id, "method": method, "params": params or {}}
                await ws.send(json.dumps(req))
                while True:
                    raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
                    data = json.loads(raw)
                    if data.get("id") == msg_id:
                        if "error" in data:
                            raise RuntimeError(f"CDP error in {method}: {data['error']}")
                        return data.get("result", {})

            await cdp("Page.enable")
            await cdp("Runtime.enable")
            await cdp(
                "Emulation.setDeviceMetricsOverride",
                {
                    "width": css_width,
                    "height": css_height,
                    "deviceScaleFactor": scale,
                    "mobile": False,
                },
            )

            for _ in range(80):
                res = await cdp(
                    "Runtime.evaluate",
                    {
                        "expression": "Boolean(window.__promoReady && typeof window.__setPromoTime === 'function')",
                        "returnByValue": True,
                    },
                )
                if res.get("result", {}).get("value") is True:
                    break
                await asyncio.sleep(0.15)

            font_ok = await cdp(
                "Runtime.evaluate",
                {
                    "expression": (
                        "document.fonts ? document.fonts.ready.then(() => "
                        "document.fonts.check('italic 48px \"Instrument Serif\"')) : false"
                    ),
                    "awaitPromise": True,
                    "returnByValue": True,
                },
            )
            if font_ok.get("result", {}).get("value") is not True:
                raise RuntimeError("Google Fonts (Instrument Serif) could not load.")
            await asyncio.sleep(0.3)

            if test_only:
                for test_sec in (8.2, 16.5, 28.0, 37.5, 45.5, 51.5):
                    await cdp(
                        "Runtime.evaluate",
                        {
                            "expression": f"window.__setPromoTime({test_sec}); true",
                            "returnByValue": True,
                        },
                    )
                    await asyncio.sleep(0.03)
                    shot = await cdp(
                        "Page.captureScreenshot",
                        {"format": "jpeg", "quality": 95, "fromSurface": True},
                    )
                    jpg_bytes = base64.b64decode(shot["data"])
                    print(f"TEST FRAME t={test_sec}s OK ({len(jpg_bytes)} bytes)", flush=True)
                return

            out_mp4.parent.mkdir(parents=True, exist_ok=True)
            ffmpeg_proc = subprocess.Popen(
                [
                    "ffmpeg",
                    "-y",
                    "-loglevel",
                    "error",
                    "-f",
                    "image2pipe",
                    "-vcodec",
                    "mjpeg",
                    "-framerate",
                    str(FPS),
                    "-i",
                    "-",
                    "-i",
                    str(wav_path),
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-crf",
                    "18",
                    "-preset",
                    "veryfast",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-movflags",
                    "+faststart",
                    "-shortest",
                    str(out_mp4),
                ],
                stdin=subprocess.PIPE,
            )
            assert ffmpeg_proc.stdin is not None

            t0 = time.monotonic()
            last_frame_bytes = b""
            for frame_idx in range(TOTAL_FRAMES):
                sec = frame_idx / float(FPS)
                await cdp(
                    "Runtime.evaluate",
                    {
                        "expression": f"window.__setPromoTime({sec:.4f}); true",
                        "returnByValue": True,
                    },
                )
                frame_bytes = b""
                for attempt in range(4):
                    try:
                        shot = await cdp(
                            "Page.captureScreenshot",
                            {"format": "jpeg", "quality": 95, "fromSurface": True},
                            timeout=10.0,
                        )
                        frame_bytes = base64.b64decode(shot["data"])
                        break
                    except Exception:
                        await asyncio.sleep(0.05 * (attempt + 1))
                if not frame_bytes:
                    frame_bytes = last_frame_bytes
                else:
                    last_frame_bytes = frame_bytes
                if frame_bytes:
                    ffmpeg_proc.stdin.write(frame_bytes)

                if (frame_idx + 1) % 120 == 0 or frame_idx == TOTAL_FRAMES - 1:
                    elapsed = time.monotonic() - t0
                    fps_eff = (frame_idx + 1) / max(elapsed, 0.1)
                    print(
                        f"  [{out_mp4.name}] frame {frame_idx + 1}/{TOTAL_FRAMES} ({elapsed:.1f}s · {fps_eff:.1f} f/s)",
                        flush=True,
                    )

            ffmpeg_proc.stdin.close()
            rc = ffmpeg_proc.wait(timeout=90)
            if rc != 0:
                raise RuntimeError(f"ffmpeg exited with code {rc}")
    finally:
        if ffmpeg_proc is not None and ffmpeg_proc.poll() is None:
            ffmpeg_proc.terminate()
        chrome_proc.terminate()
        try:
            chrome_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            chrome_proc.kill()
        shutil.rmtree(user_data_dir, ignore_errors=True)


async def main() -> None:
    test_only = "--test-frame" in sys.argv
    if not (FRONTEND_OUT / "promo.html").exists() and not (FRONTEND_OUT / "promo" / "index.html").exists():
        print("ERROR: frontend/.next-replay/promo.html not found. Build static export first.", file=sys.stderr)
        sys.exit(1)

    browser_exe = find_browser()
    print(f"Using browser: {browser_exe}", flush=True)

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    wav_path = EXPORT_DIR / "_soundtrack.wav"
    if not test_only:
        print("Synthesizing 60-second stereo soundtrack...", flush=True)
        synthesize_soundtrack(wav_path)

    server, port = start_static_server(FRONTEND_OUT)
    promo_path = "promo.html" if (FRONTEND_OUT / "promo.html").exists() else "promo/index.html"

    try:
        if test_only:
            await render_variant(
                browser_exe=browser_exe,
                url=f"http://127.0.0.1:{port}/{promo_path}?render=1&aspect=16:9",
                css_width=1280,
                css_height=720,
                scale=1.5,
                wav_path=wav_path,
                out_mp4=EXPORT_DIR / "verity-ad-16x9.mp4",
                debug_port=9235,
                test_only=True,
            )
            return

        print("Rendering 60s 16:9 Full HD (1920x1080)...", flush=True)
        await render_variant(
            browser_exe=browser_exe,
            url=f"http://127.0.0.1:{port}/{promo_path}?render=1&aspect=16:9",
            css_width=1280,
            css_height=720,
            scale=1.5,
            wav_path=wav_path,
            out_mp4=EXPORT_DIR / "verity-ad-16x9.mp4",
            debug_port=9235,
        )

        print("Rendering 60s 9:16 Vertical Reels/TikTok (1080x1920)...", flush=True)
        await render_variant(
            browser_exe=browser_exe,
            url=f"http://127.0.0.1:{port}/{promo_path}?render=1&aspect=9:16",
            css_width=540,
            css_height=960,
            scale=2.0,
            wav_path=wav_path,
            out_mp4=EXPORT_DIR / "verity-ad-9x16.mp4",
            debug_port=9236,
        )
    finally:
        server.shutdown()
        if wav_path.exists():
            wav_path.unlink(missing_ok=True)

    print("Done! Exported 60-second MP4s:", flush=True)
    for f in sorted(EXPORT_DIR.glob("*.mp4")):
        size_mb = f.stat().st_size / (1024 * 1024)
        print(f"  - {f} ({size_mb:.2f} MB)", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
