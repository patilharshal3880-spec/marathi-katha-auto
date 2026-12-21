import asyncio
import json
import os
import subprocess
from pathlib import Path

import edge_tts

BASE_DIR = Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "out"
OUT_DIR.mkdir(parents=True, exist_ok=True)

VOICE = os.environ.get("TRIAL_VOICE", "mr-IN-ManoharNeural")
FPS = 30
WIDTH = 1080
HEIGHT = 1920

SCENES = [
    {
        "id": 1,
        "kicker": "पुण्याच्या ट्रेनला",
        "headline": "मागे इंजिन का?",
        "accent": "#facc15",
        "narration": "पुण्याला निघालेली ही ट्रेन कर्जतला थांबते आणि मागून तिला अजून इंजिन जोडली जातात. पण ओढणारं इंजिन तर पुढे आहे, मग ही मागे का?"
    },
    {
        "id": 2,
        "kicker": "कर्जत ते लोणावळा",
        "headline": "बोरघाट (1:37 चढ)",
        "accent": "#facc15",
        "narration": "कारण पुढे आहे बोरघाट. इथे दर सदतीस मीटरला रूळ एक मीटर वर चढतात. ऐकायला हे खूप कमी वाटतं, पण खरी अडचण पुढे आहे."
    },
    {
        "id": 3,
        "kicker": "पुढचं इंजिन",
        "headline": "५ मजले उंच! (~15 मी.)",
        "accent": "#facc15",
        "narration": "ट्रेन अर्धा किलोमीटर लांब असते. म्हणजेच घाटात पुढचं इंजिन शेवटच्या डब्यापेक्षा जवळपास पाच मजले म्हणजे पंधरा मीटर उंच असतं."
    },
    {
        "id": 4,
        "kicker": "कल्पना करा, कपलर",
        "headline": "तुटला तर?",
        "accent": "#f87171",
        "narration": "आता समजा फक्त पुढचंच इंजिन आहे. संपूर्ण ट्रेनचा भार पहिल्या जोडणीवर म्हणजेच कपलरवर येतो. ताण वाढून कपलर तुटला, तर मागचे डबे उताराने मागे घसरण्याचा मोठा धोका असतो."
    },
    {
        "id": 5,
        "kicker": "ताकद दोन्हीकडून",
        "headline": "ओढतं + ढकलतात",
        "accent": "#38bdf8",
        "narration": "म्हणूनच मागे लावतात बँकर इंजिनं. पुढचं इंजिन ओढतं आणि मागची ढकलतात. ताण वाटला जातो आणि मागे घसरण्याचा धोकाही कमी होतो."
    },
    {
        "id": 6,
        "kicker": "बँकरशिवाय घाट चढते",
        "headline": "वंदे भारत!",
        "accent": "#4ade80",
        "narration": "पण एक ट्रेन बँकरशिवाय हा घाट चढते, ती म्हणजे वंदे भारत. कारण तिची ताकद एका इंजिनात नाही, तर अनेक डब्यांखाली वाटलेली असते. पुढच्या वेळी पुण्याला जाताना कर्जतला मागे नक्की बघा!"
    }
]


async def synth_scene_tts(text: str, out_mp3: Path, voice: str) -> list[dict]:
    """Generate natural Marathi TTS + capture exact WordBoundary timings from Edge-TTS."""
    words = []
    communicate = edge_tts.Communicate(text, voice, rate="+6%")
    with open(out_mp3, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start_s = chunk["offset"] / 10_000_000.0
                dur_s = chunk["duration"] / 10_000_000.0
                words.append({
                    "word": chunk["text"],
                    "start": round(start_s, 3),
                    "end": round(start_s + dur_s, 3)
                })
    return words


def get_duration(path: Path) -> float:
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ]).decode().strip()
    return float(out)


def whisper_word_fallback(mp3_path: Path, text: str, dur: float) -> list[dict]:
    """Use faster-whisper for word-level timestamps if WordBoundary was empty."""
    try:
        from faster_whisper import WhisperModel
        model = WhisperModel("small", device="cpu", compute_type="int8")
        segments, _ = model.transcribe(str(mp3_path), language="mr", word_timestamps=True)
        out = []
        for seg in segments:
            if seg.words:
                for w in seg.words:
                    out.append({"word": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3)})
        if out:
            return out
    except Exception as e:
        print(f"Whisper fallback skipped: {e}")
    # Safe even-spread fallback
    tokens = text.split()
    step = dur / max(1, len(tokens))
    return [{"word": t, "start": round(i * step, 3), "end": round((i + 1) * step, 3)} for i, t in enumerate(tokens)]


def build_audio_and_manifest() -> dict:
    audio_files = []
    manifest_scenes = []
    t_cursor = 0.0

    for sc in SCENES:
        mp3 = OUT_DIR / f"scene_{sc['id']}.mp3"
        print(f"TTS Scene {sc['id']} with {VOICE}...")
        words = asyncio.run(synth_scene_tts(sc["narration"], mp3, VOICE))
        dur = get_duration(mp3)
        if not words:
            words = whisper_word_fallback(mp3, sc["narration"], dur)

        # Pad 0.35s silence tail for crisp scene transitions
        padded_wav = OUT_DIR / f"scene_{sc['id']}.wav"
        subprocess.check_call([
            "ffmpeg", "-y", "-i", str(mp3),
            "-af", "apad=pad_dur=0.35",
            "-ar", "48000", "-ac", "2", str(padded_wav)
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        padded_dur = get_duration(padded_wav)
        audio_files.append(padded_wav)

        manifest_scenes.append({
            **sc,
            "start": round(t_cursor, 3),
            "duration": round(padded_dur, 3),
            "end": round(t_cursor + padded_dur, 3),
            "words": [
                {
                    "word": w["word"],
                    "start": round(t_cursor + w["start"], 3),
                    "end": round(t_cursor + w["end"], 3)
                }
                for w in words
            ]
        })
        t_cursor += padded_dur

    # Concat all narration clips
    concat_txt = OUT_DIR / "concat.txt"
    concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in audio_files), encoding="utf-8")
    voice_master = OUT_DIR / "voice_master.wav"
    subprocess.check_call([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-c", "copy", str(voice_master)
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Generate subtle copyright-free ambient bed (warm drone + light rain shimmer)
    final_audio = OUT_DIR / "final_audio.m4a"
    subprocess.check_call([
        "ffmpeg", "-y",
        "-i", str(voice_master),
        "-f", "lavfi", "-t", f"{t_cursor:.3f}",
        "-i", "anoisesrc=color=pink:amplitude=0.014,lowpass=f=900",
        "-filter_complex", "[0:a]volume=1.08[v];[1:a]volume=0.32[b];[v][b]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[aout]",
        "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", str(final_audio)
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    manifest = {
        "width": WIDTH,
        "height": HEIGHT,
        "fps": FPS,
        "totalDuration": round(t_cursor, 3),
        "scenes": manifest_scenes
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def render_frames_and_encode(manifest: dict):
    from playwright.sync_api import sync_playwright

    template_path = BASE_DIR / "index.html"
    injected_html = OUT_DIR / "render_stage.html"
    raw_html = template_path.read_text(encoding="utf-8")
    raw_html = raw_html.replace("__MANIFEST_JSON__", json.dumps(manifest, ensure_ascii=False))
    injected_html.write_text(raw_html, encoding="utf-8")

    total_frames = int(round(manifest["totalDuration"] * FPS))
    final_audio = OUT_DIR / "final_audio.m4a"
    output_mp4 = OUT_DIR / "bhorghat_trial_1080x1920.mp4"

    print(f"Rendering {total_frames} frames ({manifest['totalDuration']:.2f}s @ {FPS}fps, {WIDTH}x{HEIGHT})...")

    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "image2pipe", "-vcodec", "png", "-r", str(FPS), "-i", "-",
        "-i", str(final_audio),
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "192k", "-shortest",
        str(output_mp4)
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
        page.goto(injected_html.as_uri(), wait_until="networkidle")
        page.wait_for_timeout(400)

        for frame_idx in range(total_frames):
            t_sec = frame_idx / FPS
            page.evaluate(f"window.renderAtTime({t_sec:.4f})")
            png_bytes = page.screenshot(type="png")
            proc.stdin.write(png_bytes)
            if frame_idx % 90 == 0:
                print(f"  Frame {frame_idx}/{total_frames} ({t_sec:.1f}s)")

        browser.close()

    proc.stdin.close()
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"FFmpeg failed with exit code {ret}")
    print(f"DONE: {output_mp4} ({output_mp4.stat().st_size / (1024*1024):.2f} MB)")


def main():
    manifest = build_audio_and_manifest()
    render_frames_and_encode(manifest)


if __name__ == "__main__":
    main()
