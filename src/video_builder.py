import random
import subprocess
from pathlib import Path


def _pick_bgm() -> Path | None:
    bgm_dir = Path("assets/bgm")
    if not bgm_dir.exists():
        return None
    files = list(bgm_dir.glob("*.mp3")) + list(bgm_dir.glob("*.wav"))
    return random.choice(files) if files else None


def build_video(
    image_paths: list[Path],
    durations: list[float],
    narration_audio: Path,
    srt_path: Path,
    mode: str,
    bgm_volume: float,
    out_mp4: Path,
):
    work_dir = out_mp4.parent
    clips_dir = work_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)

    w, h = (1920, 1080) if mode == "long" else (1080, 1920)
    fps = 24
    clip_paths = []

    for idx, (img_path, dur) in enumerate(zip(image_paths, durations), start=1):
        clip_out = clips_dir / f"clip_{idx:03d}.mp4"
        frames = max(24, int(round(dur * fps)))
        # Subtle Ken Burns zoom-in
        vf = (
            f"scale={w*2}:{h*2}:force_original_aspect_ratio=increase,"
            f"crop={w*2}:{h*2},"
            f"zoompan=z='min(zoom+0.0007,1.15)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps={fps},"
            f"format=yuv420p"
        )
        subprocess.run(
            ["ffmpeg", "-y", "-loop", "1", "-i", str(img_path), "-vf", vf, "-t", f"{dur:.3f}", "-an", str(clip_out)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        clip_paths.append(clip_out)

    concat_txt = clips_dir / "clips.txt"
    concat_txt.write_text("\n".join(f"file '{c.resolve()}'" for c in clip_paths), encoding="utf-8")
    raw_video = work_dir / "raw_video.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(raw_video)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )

    # Mix narration + optional BGM, and burn clean subtitles
    bgm = _pick_bgm()
    escaped_srt = str(srt_path.resolve()).replace(":", "\\:")
    sub_style = "FontName=Noto Sans Devanagari,FontSize=20,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BackColour=&H80000000,BorderStyle=3,Outline=1,MarginV=35"
    vf_sub = f"subtitles='{escaped_srt}':force_style='{sub_style}'"

    if bgm:
        cmd = [
            "ffmpeg", "-y",
            "-i", str(raw_video),
            "-i", str(narration_audio),
            "-stream_loop", "-1", "-i", str(bgm),
            "-filter_complex",
            f"[2:a]volume={bgm_volume}[bgm];[1:a][bgm]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-vf", vf_sub,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-c:a", "aac", "-b:a", "192k", "-shortest", str(out_mp4)
        ]
    else:
        cmd = [
            "ffmpeg", "-y",
            "-i", str(raw_video),
            "-i", str(narration_audio),
            "-map", "0:v", "-map", "1:a",
            "-vf", vf_sub,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-c:a", "aac", "-b:a", "192k", "-shortest", str(out_mp4)
        ]

    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
