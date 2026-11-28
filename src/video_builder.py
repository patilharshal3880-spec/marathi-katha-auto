import os
import random
import subprocess
import textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


def _pick_bgm() -> Path | None:
    bgm_dir = Path("assets/bgm")
    if not bgm_dir.exists():
        return None
    files = list(bgm_dir.glob("*.mp3")) + list(bgm_dir.glob("*.wav"))
    return random.choice(files) if files else None


def _find_devanagari_font(size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansDevanagari-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for c in candidates:
        if os.path.exists(c):
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


def _render_scrolling_text_png(full_text: str, width: int, band_h: int, out_png: Path, is_short: bool):
    font_size = 44 if is_short else 42
    font = _find_devanagari_font(font_size)
    wrap_chars = 28 if is_short else 58

    lines = []
    for para in full_text.split("\n"):
        para = para.strip()
        if not para:
            continue
        lines.extend(textwrap.wrap(para, width=wrap_chars))
        lines.append("")  # small paragraph gap

    line_h = int(font_size * 1.45)
    # Add top & bottom padding equal to band_h so text scrolls cleanly in and out
    total_h = band_h + len(lines) * line_h + band_h
    img = Image.new("RGBA", (width, total_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    y = band_h
    for line in lines:
        if line:
            bbox = draw.textbbox((0, 0), line, font=font, stroke_width=4)
            tw = bbox[2] - bbox[0]
            x = max(40, (width - tw) // 2)
            draw.text(
                (x, y),
                line,
                font=font,
                fill=(255, 255, 255, 255),
                stroke_width=4,
                stroke_fill=(0, 0, 0, 235),
            )
        y += line_h

    img.save(out_png, "PNG")
    return total_h


def build_video(
    image_paths: list[Path],
    durations: list[float],
    narration_audio: Path,
    full_text: str,
    mode: str,
    bgm_volume: float,
    out_mp4: Path,
):
    work_dir = out_mp4.parent
    clips_dir = work_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)

    is_short = (mode == "short")
    w, h = (1080, 1920) if is_short else (1920, 1080)
    fps = 24
    clip_paths = []

    for idx, (img_path, dur) in enumerate(zip(image_paths, durations), start=1):
        clip_out = clips_dir / f"clip_{idx:03d}.mp4"
        frames = max(24, int(round(dur * fps)))
        vf = (
            f"scale={w*2}:{h*2}:force_original_aspect_ratio=increase,"
            f"crop={w*2}:{h*2},"
            f"zoompan=z='min(zoom+0.0008,1.16)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps={fps},"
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

    total_dur = max(1.0, sum(durations))
    band_h = 520 if is_short else 300
    band_y = 1120 if is_short else 730
    scroll_png = work_dir / "scroll_text.png"
    total_scroll_h = _render_scrolling_text_png(full_text, w, band_h, scroll_png, is_short)
    scroll_dist = max(1, total_scroll_h - band_h)

    bgm = _pick_bgm()
    # Smooth upward scrolling crop window overlaid onto the scene (no black box, 100% accurate Devanagari)
    video_filter = (
        f"[1:v]format=rgba,crop={w}:{band_h}:0:'min({scroll_dist},t*{scroll_dist}/{total_dur:.3f})'[scr];"
        f"[0:v][scr]overlay=0:{band_y}[vout]"
    )

    if bgm:
        cmd = [
            "ffmpeg", "-y",
            "-i", str(raw_video),
            "-loop", "1", "-t", f"{total_dur:.3f}", "-i", str(scroll_png),
            "-i", str(narration_audio),
            "-stream_loop", "-1", "-i", str(bgm),
            "-filter_complex",
            f"{video_filter};[3:a]volume={bgm_volume}[bgm];[2:a][bgm]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-c:a", "aac", "-b:a", "192k", "-shortest", str(out_mp4)
        ]
    else:
        cmd = [
            "ffmpeg", "-y",
            "-i", str(raw_video),
            "-loop", "1", "-t", f"{total_dur:.3f}", "-i", str(scroll_png),
            "-i", str(narration_audio),
            "-filter_complex",
            video_filter,
            "-map", "[vout]", "-map", "2:a",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-c:a", "aac", "-b:a", "192k", "-shortest", str(out_mp4)
        ]

    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
