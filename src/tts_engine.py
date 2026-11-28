import asyncio
import os
import subprocess
import wave
from pathlib import Path
import edge_tts
from google import genai
from google.genai import types


def _get_audio_duration(path: Path) -> float:
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)


def _format_srt_time(seconds: float) -> str:
    ms = int(round((seconds - int(seconds)) * 1000))
    s = int(seconds) % 60
    m = (int(seconds) // 60) % 60
    h = int(seconds) // 3600
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _gemini_tts_chunk(text: str, voice_name: str, lang: str, out_wav: Path) -> bool:
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        return False
    style_prompt = (
        f"Read this {lang} emotional family story like a warm, deeply expressive Indian storyteller. "
        "Use natural breathing pauses, gentle suspense during twists, and heartfelt softness in sad moments:\n\n"
        f"{text}"
    )
    for model_name in ("gemini-3.8-flash-tts", "gemini-3.1-flash-tts-preview"):
        try:
            client = genai.Client(api_key=api_key)
            resp = client.models.generate_content(
                model=model_name,
                contents=style_prompt,
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                        )
                    ),
                ),
            )
            part = resp.candidates[0].content.parts[0]
            pcm_data = part.inline_data.data
            with wave.open(str(out_wav), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(24000)
                wf.writeframes(pcm_data)
            if out_wav.exists() and out_wav.stat().st_size > 1000:
                print(f"[TTS] Generated audio with {model_name} ({voice_name})")
                return True
        except Exception as exc:
            print(f"[TTS] {model_name} failed: {exc}")
    return False


async def _edge_tts_async(text: str, voice: str, out_mp3: Path):
    communicate = edge_tts.Communicate(text, voice, rate="-4%")
    await communicate.save(str(out_mp3))


def _chunk_words_for_flow(text: str, words_per_line: int = 4) -> list[str]:
    words = text.split()
    if not words:
        return [text]
    return [" ".join(words[i:i + words_per_line]) for i in range(0, len(words), words_per_line)]


def synthesize_scenes(scenes: list, config: dict, work_dir: Path) -> tuple[list, Path, Path]:
    audio_dir = work_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    lang = config.get("language", "marathi").lower()
    gender = config.get("speaker_gender", "female").lower()
    gemini_voice = config.get("gemini_voices", {}).get(gender, "Aoede")
    edge_voice = config.get("edge_voices", {}).get(lang, {}).get(gender, "mr-IN-AarohiNeural")

    scene_durations = []
    segment_files = []
    srt_lines = []
    cursor = 0.0

    for idx, scene in enumerate(scenes, start=1):
        text = scene["narration"].strip()
        wav_path = audio_dir / f"scene_{idx:03d}.wav"
        mp3_path = audio_dir / f"scene_{idx:03d}.mp3"

        used_gemini = False
        if idx <= 10:
            used_gemini = _gemini_tts_chunk(text, gemini_voice, lang, wav_path)

        if used_gemini:
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(wav_path), "-ar", "44100", "-ac", "2", str(mp3_path)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
        else:
            print(f"[TTS] Using Edge TTS backup ({edge_voice}) for scene {idx}")
            asyncio.run(_edge_tts_async(text, edge_voice, mp3_path))
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(mp3_path), "-ar", "44100", "-ac", "2", str(wav_path)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(wav_path), str(mp3_path)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )

        dur = _get_audio_duration(mp3_path)
        scene_durations.append(dur)
        segment_files.append(mp3_path)

        # Flowing 3-4 word chunks so subtitles move smoothly without blocking the scene
        chunks = _chunk_words_for_flow(text, words_per_line=4)
        total_chars = max(1, sum(len(c) for c in chunks))
        sub_cursor = cursor
        for chunk in chunks:
            part_dur = dur * (len(chunk) / total_chars)
            srt_idx = len(srt_lines) + 1
            srt_lines.append(
                f"{srt_idx}\n{_format_srt_time(sub_cursor)} --> {_format_srt_time(sub_cursor + part_dur)}\n{chunk}\n"
            )
            sub_cursor += part_dur
        cursor += dur

    concat_list = audio_dir / "concat.txt"
    concat_list.write_text("\n".join(f"file '{p.resolve()}'" for p in segment_files), encoding="utf-8")
    full_audio = work_dir / "narration.mp3"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(full_audio)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )

    srt_path = work_dir / "subtitles.srt"
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")
    return scene_durations, full_audio, srt_path
