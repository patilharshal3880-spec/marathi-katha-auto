import asyncio
import base64
import os
import subprocess
import time
from pathlib import Path
import edge_tts
from google import genai


def _get_audio_duration(path: Path) -> float:
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)


def _gemini_tts_chunk(text: str, voice_name: str, out_wav: Path, retries: int = 3) -> bool:
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        return False
    style = "warm, deeply emotional Indian storyteller with natural pauses and heartfelt tone"
    # 60-second (60000 ms) timeout prevents hanging indefinitely
    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta", "timeout": 60000})

    for attempt in range(1, retries + 1):
        for model_name in ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"):
            try:
                interaction = client.interactions.create(
                    model=model_name,
                    input=[{
                        "type": "user_input",
                        "content": [{
                            "type": "text",
                            "text": text,
                            "annotations": [{
                                "type": "speech_metadata",
                                "style": style,
                            }],
                        }],
                    }],
                    response_format={"type": "audio"},
                    generation_config={
                        "speech_config": [{"voice": voice_name}]
                    },
                )
                if getattr(interaction, "output_audio", None) and interaction.output_audio.data:
                    out_wav.write_bytes(base64.b64decode(interaction.output_audio.data))
                    if out_wav.exists() and out_wav.stat().st_size > 1000:
                        print(f"[TTS] Generated chunk with {model_name} ({voice_name})", flush=True)
                        return True
            except Exception as exc:
                print(f"[TTS] {model_name} attempt {attempt} failed: {exc}", flush=True)
        if attempt < retries:
            print("[TTS] Waiting 20s before retry...", flush=True)
            time.sleep(20)
    return False


async def _edge_tts_async(text: str, voice: str, out_mp3: Path):
    communicate = edge_tts.Communicate(text, voice, rate="+2%")
    await communicate.save(str(out_mp3))


def _render_edge_all(groups: list, edge_voice: str, audio_dir: Path) -> tuple[list, list]:
    scene_durations = []
    segment_files = []
    for g_idx, group in enumerate(groups, start=1):
        combined_text = "\n\n".join(s["narration"].strip() for s in group if s.get("narration"))
        wav_path = audio_dir / f"edge_{g_idx:03d}.wav"
        mp3_path = audio_dir / f"edge_{g_idx:03d}.mp3"
        asyncio.run(_edge_tts_async(combined_text, edge_voice, mp3_path))
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(mp3_path), "-ar", "44100", "-ac", "2", str(wav_path)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(wav_path), str(mp3_path)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        chunk_dur = _get_audio_duration(mp3_path)
        segment_files.append(mp3_path)
        total_chars = max(1, sum(len(s.get("narration", "").strip()) for s in group))
        for s in group:
            s_chars = max(1, len(s.get("narration", "").strip()))
            scene_durations.append(chunk_dur * (s_chars / total_chars))
    return scene_durations, segment_files


def synthesize_scenes(scenes: list, config: dict, work_dir: Path) -> tuple[list, Path, None]:
    audio_dir = work_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    lang = config.get("language", "marathi").lower()
    gender = config.get("speaker_gender", "female").lower()
    gemini_voice = config.get("gemini_voices", {}).get(gender, "Sulafat")
    edge_voice = config.get("edge_voices", {}).get(lang, {}).get(gender, "mr-IN-AarohiNeural")

    n = len(scenes)
    group_size = n if n <= 8 else max(1, (n + 3) // 4)
    groups = [scenes[i:i + group_size] for i in range(0, n, group_size)]
    print(f"[TTS] Synthesizing {n} scenes in {len(groups)} API call(s)...", flush=True)

    scene_durations = []
    segment_files = []
    gemini_failed = False

    for g_idx, group in enumerate(groups, start=1):
        if g_idx > 1:
            print("[TTS] Pausing 20s between chunks to respect free-tier RPM...", flush=True)
            time.sleep(20)

        combined_text = "\n\n".join(s["narration"].strip() for s in group if s.get("narration"))
        wav_path = audio_dir / f"chunk_{g_idx:03d}.wav"
        mp3_path = audio_dir / f"chunk_{g_idx:03d}.mp3"

        if not _gemini_tts_chunk(combined_text, gemini_voice, wav_path, retries=3):
            print(f"[TTS] Gemini failed on chunk {g_idx}. Switching ENTIRE video to Edge TTS ({edge_voice}) for 100% voice consistency!", flush=True)
            gemini_failed = True
            break

        subprocess.run(
            ["ffmpeg", "-y", "-i", str(wav_path), "-ar", "44100", "-ac", "2", str(mp3_path)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        chunk_dur = _get_audio_duration(mp3_path)
        segment_files.append(mp3_path)

        total_chars = max(1, sum(len(s.get("narration", "").strip()) for s in group))
        for s in group:
            s_chars = max(1, len(s.get("narration", "").strip()))
            scene_durations.append(chunk_dur * (s_chars / total_chars))

    if gemini_failed:
        scene_durations, segment_files = _render_edge_all(groups, edge_voice, audio_dir)

    concat_list = audio_dir / "concat.txt"
    concat_list.write_text("\n".join(f"file '{p.resolve()}'" for p in segment_files), encoding="utf-8")
    full_audio = work_dir / "narration.mp3"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(full_audio)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )

    print(f"[TTS] Complete! Total duration: {sum(scene_durations):.1f}s", flush=True)
    return scene_durations, full_audio, None
