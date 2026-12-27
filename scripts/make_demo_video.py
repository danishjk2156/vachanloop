"""Automated 15-second demo video pipeline for VachanLoop Micro-Bridges.

Pipeline:
1. Synthesizes crisp en-IN voiceover via Sarvam Bulbul v4 Flash REST (48 kHz WAV).
2. Pre-warms SQLite glossary_cache so the `Cached · ₹0` badge displays cleanly.
3. Records a clean 1920x1080 Playwright run with custom cursor & terracotta click ripples.
4. Applies Recordly-style eased zooms, subtle editorial framing, captions, and outro via
   `video-generation-skill/recordly_edit.py` (`plan.json`).
5. Normalizes audio (`loudnorm`), syncs video length cleanly to voiceover, and exports
   H.264/AAC MP4 (`yuv420p`) ready for X / LinkedIn.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = ROOT / "demo"
DEMO_DIR.mkdir(parents=True, exist_ok=True)

RECORDLY_SCRIPT = Path(
    r"C:\Users\Danish\.gemini\config\skills\video-generation-skill\recordly_edit.py"
)

VOICEOVER_SCRIPT = (
    "Stuck on dense English books? Meet VachanLoop. "
    "Skip whole-book translations, keep reading real paper. "
    "Sarvam Mayura turns tricky idioms into everyday Tanglish, "
    "keeping book terms natural, cached in SQLite at zero rupees. "
    "Read deeper. Built with Sarvam."
)

FRONTEND_URL = "http://localhost:3000"
BACKEND_URL = "http://127.0.0.1:8000"
BOOK_ID = 2
CHAPTER_ID = 1

CURSOR_AND_RIPPLE_JS = r"""
(() => {
  if (document.getElementById('vl-demo-cursor')) return;
  const style = document.createElement('style');
  style.textContent = `
    * { cursor: none !important; }
    #vl-demo-cursor {
      position: fixed;
      width: 20px;
      height: 20px;
      border-radius: 9999px;
      background: rgba(194, 89, 63, 0.92);
      border: 2.5px solid #FAF7F2;
      box-shadow: 0 3px 12px rgba(28, 25, 23, 0.35);
      pointer-events: none;
      z-index: 2147483647;
      transform: translate(-50%, -50%);
      transition: transform 0.08s ease;
      left: 960px;
      top: 540px;
    }
    .vl-ripple {
      position: fixed;
      width: 24px;
      height: 24px;
      border-radius: 9999px;
      border: 3px solid #C2593F;
      background: rgba(194, 89, 63, 0.22);
      pointer-events: none;
      z-index: 2147483646;
      transform: translate(-50%, -50%) scale(1);
      animation: vl-ripple-anim 0.65s ease-out forwards;
    }
    @keyframes vl-ripple-anim {
      to {
        transform: translate(-50%, -50%) scale(3.4);
        opacity: 0;
      }
    }
  `;
  document.head.appendChild(style);
  const cursor = document.createElement('div');
  cursor.id = 'vl-demo-cursor';
  document.body.appendChild(cursor);

  document.addEventListener('mousemove', (e) => {
    cursor.style.left = e.clientX + 'px';
    cursor.style.top = e.clientY + 'px';
  }, true);

  document.addEventListener('mousedown', (e) => {
    cursor.style.transform = 'translate(-50%, -50%) scale(0.78)';
    const ripple = document.createElement('div');
    ripple.className = 'vl-ripple';
    ripple.style.left = e.clientX + 'px';
    ripple.style.top = e.clientY + 'px';
    document.body.appendChild(ripple);
    setTimeout(() => ripple.remove(), 700);
  }, true);

  document.addEventListener('mouseup', () => {
    cursor.style.transform = 'translate(-50%, -50%) scale(1)';
  }, true);
})();
"""


def load_sarvam_api_key() -> str:
    env_key = os.environ.get("SARVAM_API_KEY", "").strip()
    if env_key:
        return env_key
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("SARVAM_API_KEY="):
                return stripped.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError("SARVAM_API_KEY not found in environment or .env")


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out)


def generate_voiceover(wav_path: Path) -> float:
    if wav_path.exists() and wav_path.stat().st_size > 1000:
        dur = probe_duration(wav_path)
        print(f"[1/5] Reusing existing Bulbul voiceover: {wav_path.name} ({dur:.2f}s)")
        return dur
    api_key = load_sarvam_api_key()
    print("[1/5] Generating Bulbul v4 Flash voiceover (en-IN, 48 kHz WAV, pace=1.1)...")
    resp = httpx.post(
        "https://api.sarvam.ai/text-to-speech",
        headers={
            "api-subscription-key": api_key,
            "Content-Type": "application/json",
        },
        json={
            "text": VOICEOVER_SCRIPT,
            "language_code": "en-IN",
            "model": "bulbul:v4-flash",
            "speaker": "simran_en_customer",
            "pace": 1.1,
            "speech_sample_rate": 48000,
            "output_audio_codec": "wav",
        },
        timeout=60.0,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"Bulbul TTS error {resp.status_code}: {resp.text[:300]}")
    audios = resp.json().get("audios") or []
    if not audios:
        raise RuntimeError("Bulbul TTS returned no audio data.")
    wav_path.write_bytes(base64.b64decode(audios[0]))
    dur = probe_duration(wav_path)
    print(f"      Voiceover ready: {wav_path.name} ({dur:.2f}s)")
    return dur


def prewarm_glossary_cache() -> None:
    print("[2/5] Pre-warming SQLite glossary_cache and Next.js routes...")
    r = httpx.post(
        f"{BACKEND_URL}/api/books/{BOOK_ID}/chapters/{CHAPTER_ID}/glossary",
        json={"mode": "code-mixed"},
        timeout=60.0,
    )
    r.raise_for_status()
    data = r.json()
    print(f"      Glossary ready: {len(data.get('entries', []))} entries (cache_hit={data.get('cache_hit')})")
    # Warm Next.js dev compilation so the recorded video transitions instantly.
    httpx.get(f"{FRONTEND_URL}/", timeout=30.0)
    httpx.get(f"{FRONTEND_URL}/books/{BOOK_ID}", timeout=30.0)
    print("      Next.js routes warmed.")


def smooth_move_and_click(page: Page, locator, steps: int = 26, pause_after: float = 0.25) -> tuple[float, float]:
    box = locator.bounding_box()
    if not box:
        locator.click()
        return 0.5, 0.5
    tx = box["x"] + box["width"] / 2
    ty = box["y"] + box["height"] / 2
    page.mouse.move(tx, ty, steps=steps)
    time.sleep(0.18)
    page.mouse.click(tx, ty)
    time.sleep(pause_after)
    return tx / 1920.0, ty / 1080.0


def smooth_hover(page: Page, locator, steps: int = 22, hold: float = 0.45) -> tuple[float, float]:
    box = locator.bounding_box()
    if not box:
        return 0.5, 0.5
    tx = box["x"] + box["width"] / 2
    ty = box["y"] + box["height"] / 2
    page.mouse.move(tx, ty, steps=steps)
    time.sleep(hold)
    return tx / 1920.0, ty / 1080.0


def record_browser_flow() -> tuple[Path, dict]:
    print("[3/5] Recording 1920x1080 browser flow with Playwright...")
    raw_dir = DEMO_DIR / "pw_raw"
    if raw_dir.exists():
        shutil.rmtree(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)

    marks: dict = {"clicks": [], "events": {}}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, channel="chrome")
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            record_video_dir=str(raw_dir),
            record_video_size={"width": 1920, "height": 1080},
        )
        page = context.new_page()
        page.add_init_script(CURSOR_AND_RIPPLE_JS)

        t0 = time.monotonic()

        def mark(name: str, extra: dict | None = None):
            marks["events"][name] = {"t": round(time.monotonic() - t0, 2), **(extra or {})}

        # Pre-load bookshelf cleanly, reset start timer once settled.
        page.goto(FRONTEND_URL, wait_until="networkidle")
        page.wait_for_selector("text=1984", timeout=15000)
        page.evaluate(CURSOR_AND_RIPPLE_JS)
        t0 = time.monotonic()
        mark("start")

        # Shot 1 (0.0 - 3.0s): Bookshelf hero + glide to 1984 card Open Book ->
        time.sleep(1.5)
        open_btn = page.locator("article", has_text="1984").locator("a", has_text="Open Book")
        open_btn.scroll_into_view_if_needed()
        x, y = smooth_move_and_click(page, open_btn, steps=28, pause_after=0.1)
        marks["clicks"].append({"t": marks["events"]["start"]["t"] + 2.0, "x": x, "y": y})
        page.wait_for_url(f"**/books/{BOOK_ID}", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector("text=Micro-Bridges", timeout=20000)
        page.evaluate(CURSOR_AND_RIPPLE_JS)
        mark("workspace_loaded")

        # Shot 2 (3.0 - 6.0s): Workspace pause -> click Micro-Bridges tab
        time.sleep(1.1)
        tab_btn = page.locator("nav[aria-label='Workspace views'] button", has_text="Micro-Bridges")
        tx, ty = smooth_move_and_click(page, tab_btn, steps=26, pause_after=0.35)
        mark("tab_clicked", {"x": round(tx, 3), "y": round(ty, 3)})

        # Shot 3 (6.0 - 9.0s): Click code-mixed toggle -> click Bilingual Micro-Bridges
        cm_btn = page.locator("button", has_text="code-mixed").first
        cx, cy = smooth_move_and_click(page, cm_btn, steps=22, pause_after=0.25)
        mark("mode_clicked", {"x": round(cx, 3), "y": round(cy, 3)})

        fetch_btn = page.locator("button", has_text="Bilingual Micro-Bridges").first
        fx, fy = smooth_move_and_click(page, fetch_btn, steps=22, pause_after=0.3)
        page.wait_for_selector("text=Cached", timeout=15000)
        mark("cards_loaded", {"x": round(fx, 3), "y": round(fy, 3)})

        # Shot 4 (9.0 - 12.5s): Hover smoothly across Tanglish cards + Cached pill
        time.sleep(0.35)
        for phrase in ["blew the Party to atoms", "turns up in the wrong stratum"]:
            loc = page.locator("text=" + phrase).first
            if loc.count() > 0:
                px, py = smooth_hover(page, loc, steps=24, hold=0.85)
                mark(f"hover_{phrase[:8]}", {"x": round(px, 3), "y": round(py, 3)})

        cached_loc = page.locator("text=Cached").first
        if cached_loc.count() > 0:
            bx, by = smooth_hover(page, cached_loc, steps=20, hold=0.9)
            mark("hover_cached", {"x": round(bx, 3), "y": round(by, 3)})

        # Shot 5 (12.5 - 15.0s): Clean hold for outro
        page.mouse.move(960, 540, steps=18)
        time.sleep(1.5)
        mark("end")

        video_path = Path(page.video.path())
        context.close()
        browser.close()

    # Convert Playwright webm -> crisp 1080p 30fps CFR MP4 source for Recordly
    cfr_mp4 = DEMO_DIR / "source_1080p.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-vf",
            "fps=30,scale=1920:1080:flags=lanczos",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            str(cfr_mp4),
        ],
        check=True,
    )
    src_dur = probe_duration(cfr_mp4)
    print(f"      Recorded source MP4: {cfr_mp4.name} ({src_dur:.2f}s)")
    print("      Marks:", json.dumps(marks["events"]))
    return cfr_mp4, marks


def build_recordly_plan(src_dur: float, marks: dict, plan_path: Path) -> None:
    ev = marks["events"]
    t_ws = ev.get("workspace_loaded", {}).get("t", 3.0)
    t_tab = ev.get("tab_clicked", {}).get("t", 5.0)
    t_cards = ev.get("cards_loaded", {}).get("t", 7.5)
    t_cached = ev.get("hover_cached", {}).get("t", max(t_cards + 2.0, src_dur - 2.5))

    plan = {
        "output": {"width": 1920, "height": 1080, "fps": 30, "crf": 18},
        "trim": {"start": 0.0, "end": round(src_dur, 2)},
        "zoom": {"ramp": 0.65, "merge_gap": 1.2, "motion_blur": True},
        "zooms": [
            {
                "start": round(max(0.5, t_tab - 0.3), 2),
                "end": round(min(src_dur - 1.5, t_cards + 0.6), 2),
                "x": 0.56,
                "y": 0.25,
                "scale": 1.45,
            },
            {
                "start": round(min(src_dur - 2.0, t_cards + 0.7), 2),
                "end": round(min(src_dur - 0.8, t_cached + 0.8), 2),
                "x": 0.58,
                "y": 0.52,
                "scale": 1.32,
            },
        ],
        "annotations": [
            {
                "text": "VachanLoop  ·  Read Paper, Think Bilingual",
                "start": 0.2,
                "end": round(max(2.0, t_ws), 2),
                "x": 0.5,
                "y": 0.90,
                "size": 0.030,
                "bg": "#1E3F35E6",
            },
            {
                "text": "Document AI + Sarvam 105B  ·  Extracts Tricky Idioms",
                "start": round(t_ws, 2),
                "end": round(max(t_ws + 1.5, t_tab + 0.6), 2),
                "x": 0.5,
                "y": 0.90,
                "size": 0.028,
                "bg": "#1E3F35E6",
            },
            {
                "text": 'Mayura v1  ·  mode="code-mixed"',
                "start": round(t_tab + 0.6, 2),
                "end": round(max(t_tab + 2.0, t_cards + 0.5), 2),
                "x": 0.5,
                "y": 0.90,
                "size": 0.028,
                "bg": "#1E3F35E6",
            },
            {
                "text": "Cached · ₹0  ·  SQLite glossary_cache",
                "start": round(t_cards + 0.5, 2),
                "end": round(max(t_cards + 2.0, src_dur - 0.4), 2),
                "x": 0.5,
                "y": 0.90,
                "size": 0.028,
                "bg": "#1E3F35E6",
            },
        ],
        "style": {
            "background": {"type": "gradient", "colors": ["#1E3F35", "#2D5245"], "angle": 135},
            "padding": 0.045,
            "radius": 20,
            "shadow": {"blur": 36, "opacity": 0.42, "offset_y": 14},
        },
        "outro": {
            "title": "VachanLoop",
            "subtitle": "Document AI · Sarvam 105B · Mayura v1 · @SarvamAI @SarvamForDevs",
            "duration": 2.2,
        },
        "mute": True,
    }
    plan_path.write_text(json.dumps(plan, indent=2), encoding="utf-8")


def render_and_mux(src_mp4: Path, plan_path: Path, wav_path: Path, final_mp4: Path) -> None:
    print("[4/5] Rendering Recordly-style edited video...")
    edited_mp4 = DEMO_DIR / "edited_silent.mp4"
    subprocess.run(
        [
            sys.executable,
            str(RECORDLY_SCRIPT),
            "render",
            str(src_mp4),
            str(plan_path),
            "-o",
            str(edited_mp4),
        ],
        check=True,
    )

    vid_dur = probe_duration(edited_mp4)
    aud_dur = probe_duration(wav_path)
    # Match video tempo lightly so visual story and full Bulbul voiceover finish together cleanly.
    target_dur = round(aud_dur + 0.4, 2)
    tempo_factor = target_dur / vid_dur
    print(f"[5/5] Muxing + normalizing audio (video {vid_dur:.2f}s -> {target_dur:.2f}s, voice {aud_dur:.2f}s)...")

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(edited_mp4),
            "-i",
            str(wav_path),
            "-filter_complex",
            (
                f"[0:v]setpts={tempo_factor:.5f}*PTS,fps=30[v];"
                f"[1:a]loudnorm=I=-14:TP=-1.5:LRA=11,apad=pad_dur=0.6[a]"
            ),
            "-map",
            "[v]",
            "-map",
            "[a]",
            "-t",
            f"{target_dur:.2f}",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(final_mp4),
        ],
        check=True,
    )

    size_mb = final_mp4.stat().st_size / (1024 * 1024)
    final_dur = probe_duration(final_mp4)
    print(f"\nDONE: {final_mp4}")
    print(f"      Duration: {final_dur:.2f}s | Size: {size_mb:.2f} MB")


def main() -> None:
    wav_path = DEMO_DIR / "voiceover.wav"
    plan_path = DEMO_DIR / "plan.json"
    final_mp4 = DEMO_DIR / "vachanloop-micro-bridges-15s.mp4"

    generate_voiceover(wav_path)
    prewarm_glossary_cache()
    src_mp4, marks = record_browser_flow()
    build_recordly_plan(probe_duration(src_mp4), marks, plan_path)
    render_and_mux(src_mp4, plan_path, wav_path, final_mp4)


if __name__ == "__main__":
    main()
