import os
import random
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


CTA_LABELS = {
    "marathi": ("लाईक करा", "सबस्क्राईब", "संपूर्ण कथा ऐकण्यासाठी खालील लिंकवर क्लिक करा!", "कमेंटमध्ये तुमचे मत नक्की कळवा!"),
    "hindi": ("लाइक करें", "सब्सक्राइब", "पूरी कहानी सुनने के लिए नीचे लिंक पर क्लिक करें!", "कमेंट में अपनी राय ज़रूर लिखें!"),
    "english": ("Like", "Subscribe", "Click the link below to watch the full story!", "Share your thoughts in the comments!"),
}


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


def _wrap_by_pixels(text: str, font: ImageFont.FreeTypeFont, max_w: int, draw: ImageDraw.ImageDraw) -> list[str]:
    words = text.strip().split()
    if not words:
        return []
    lines, cur = [], words[0]
    for w in words[1:]:
        cand = f"{cur} {w}"
        if draw.textlength(cand, font=font) <= max_w:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _draw_thumb_icon(draw: ImageDraw.ImageDraw, cx: int, cy: int, color):
    draw.rectangle([cx - 18, cy - 4, cx - 7, cy + 16], fill=color)
    draw.polygon([(cx - 5, cy - 2), (cx + 2, cy - 18), (cx + 9, cy - 18), (cx + 7, cy - 4), (cx + 18, cy - 4), (cx + 16, cy + 16), (cx - 5, cy + 16)], fill=color)


def _draw_bell_icon(draw: ImageDraw.ImageDraw, cx: int, cy: int, color):
    draw.chord([cx - 15, cy - 16, cx + 15, cy + 10], 180, 360, fill=color)
    draw.rectangle([cx - 15, cy - 4, cx + 15, cy + 9], fill=color)
    draw.rectangle([cx - 20, cy + 7, cx + 20, cy + 13], fill=color)
    draw.ellipse([cx - 5, cy + 13, cx + 5, cy + 20], fill=color)


def _draw_down_arrow(draw: ImageDraw.ImageDraw, cx: int, cy: int, color):
    draw.rectangle([cx - 5, cy - 16, cx + 5, cy + 4], fill=color)
    draw.polygon([(cx - 16, cy + 2), (cx + 16, cy + 2), (cx, cy + 18)], fill=color)


def _render_cta_card_png(lang: str, is_short: bool, out_png: Path) -> tuple[int, int]:
    w = 980 if is_short else 900
    h = 256 if is_short else 184
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle([4, 4, w - 4, h - 4], radius=40, fill=(18, 12, 20, 232), outline=(255, 205, 86, 235), width=6)

    like_lbl, sub_lbl, short_sub, long_sub = CTA_LABELS.get(lang, CTA_LABELS["marathi"])
    f_btn = _find_devanagari_font(40 if is_short else 36) if lang != "english" else ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 40 if is_short else 36)
    f_sub = _find_devanagari_font(35 if is_short else 33) if lang != "english" else ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 35 if is_short else 33)

    bw = 350 if is_short else 330
    bh = 88 if is_short else 80
    gap = 36
    cx = w // 2
    bx1 = cx - bw - gap // 2
    bx2 = cx + gap // 2
    by = 32

    draw.rounded_rectangle([bx1, by, bx1 + bw, by + bh], radius=26, fill=(255, 255, 255, 245))
    _draw_thumb_icon(draw, bx1 + 56, by + bh // 2, (20, 20, 20))
    draw.text((bx1 + bw // 2 + 24, by + bh // 2), like_lbl, font=f_btn, fill=(20, 20, 20), anchor="mm")

    draw.rounded_rectangle([bx2, by, bx2 + bw, by + bh], radius=26, fill=(220, 38, 38, 255))
    _draw_bell_icon(draw, bx2 + 52, by + bh // 2, (255, 255, 255))
    draw.text((bx2 + bw // 2 + 24, by + bh // 2), sub_lbl, font=f_btn, fill=(255, 255, 255), anchor="mm")

    if is_short:
        _draw_down_arrow(draw, 70, 184, (255, 224, 102))
        draw.text((cx + 24, 184), short_sub, font=f_sub, fill=(255, 224, 102), anchor="mm")
    else:
        draw.text((cx, 144), long_sub, font=f_sub, fill=(255, 224, 102), anchor="mm")

    img.save(out_png, "PNG")
    return w, h


def _generate_pop_bell_sound(out_wav: Path):
    subprocess.run([
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", "sine=frequency=880:duration=0.18",
        "-f", "lavfi", "-i", "sine=frequency=1320:duration=0.35",
        "-filter_complex",
        "[0:a]afade=t=out:st=0.05:d=0.13,volume=0.28[a0];"
        "[1:a]adelay=110|110,afade=t=out:st=0.12:d=0.23,volume=0.25[a1];"
        "[a0][a1]amix=inputs=2:duration=longest[out]",
        "-map", "[out]", "-ar", "44100", "-ac", "2", str(out_wav)
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _prepare_continuous_scroll(scene_texts: list[str], w: int, band_h: int, is_short: bool):
    font_size = 72 if is_short else 68
    margin_x = 60 if is_short else 80
    max_text_w = w - (margin_x * 2)
    font = _find_devanagari_font(font_size)
    line_h = int(font_size * 1.48)
    para_gap = int(line_h * 0.70)

    dummy = Image.new("RGBA", (10, 10))
    dummy_draw = ImageDraw.Draw(dummy)

    lead_in = int(band_h * 0.55)
    y_cursor = lead_in
    all_lines = []  # (global_y, line_text)
    scene_spans = []  # (y_start, y_end)

    for s_text in scene_texts:
        y_start = y_cursor
        lines = _wrap_by_pixels(s_text, font, max_text_w, dummy_draw)
        for line in lines:
            all_lines.append((y_cursor, line))
            y_cursor += line_h
        if lines:
            y_cursor += para_gap
        scene_spans.append((y_start, y_cursor))

    viewports = []
    prev_vp = 0
    for idx, (_, y_end) in enumerate(scene_spans):
        if idx == len(scene_spans) - 1:
            target_vp = max(prev_vp + 1, y_end - int(band_h * 0.65))
        else:
            target_vp = max(prev_vp + 1, y_end - int(band_h * 0.45))
        viewports.append((prev_vp, target_vp))
        prev_vp = target_vp

    return font, line_h, all_lines, viewports


def _render_scene_slice_png(
    all_lines: list[tuple[int, str]],
    vp_start: int,
    vp_end: int,
    w: int,
    band_h: int,
    font: ImageFont.FreeTypeFont,
    line_h: int,
    out_png: Path,
) -> int:
    slice_h = max(band_h + 2, (vp_end - vp_start) + band_h)
    img = Image.new("RGBA", (w, slice_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    y_min = vp_start - line_h
    y_max = vp_start + slice_h + line_h
    for gy, line in all_lines:
        if y_min <= gy <= y_max:
            draw.text(
                (w // 2, gy - vp_start),
                line,
                font=font,
                fill=(255, 255, 255, 255),
                stroke_width=5,
                stroke_fill=(0, 0, 0, 240),
                anchor="ma",
            )

    img.save(out_png, "PNG")
    return vp_end - vp_start


def build_video(
    image_paths: list[Path],
    durations: list[float],
    narration_audio: Path,
    full_text: str,
    lang: str,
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
    band_h = 1580 if is_short else 980
    band_y = 140 if is_short else 50

    scene_texts = [t.strip() for t in full_text.split("\n\n") if t.strip()]
    while len(scene_texts) < len(image_paths):
        scene_texts.append("")

    font, line_h, all_lines, viewports = _prepare_continuous_scroll(scene_texts, w, band_h, is_short)

    print(f"[VID] Rendering {len(image_paths)} clips with zero-gap full-screen Devanagari scroll...", flush=True)
    clip_paths = []

    for idx, (img_path, dur, (vp_start, vp_end)) in enumerate(zip(image_paths, durations, viewports), start=1):
        clip_out = clips_dir / f"clip_{idx:03d}.mp4"
        txt_png = clips_dir / f"txt_{idx:03d}.png"
        scroll_dist = max(1, _render_scene_slice_png(all_lines, vp_start, vp_end, w, band_h, font, line_h, txt_png))
        safe_dur = max(0.5, dur)

        sw, sh = int(w * 1.12), int(h * 1.12)
        vf = (
            f"[0:v]scale={sw}:{sh}:force_original_aspect_ratio=increase,"
            f"crop={sw}:{sh},"
            f"crop={w}:{h}:'(iw-{w})*min(1,t/{safe_dur:.3f})':'(ih-{h})/2',"
            f"drawbox=x=0:y=0:w={w}:h={h}:color=black@0.38:t=fill[bg];"
            f"[1:v]format=rgba,crop={w}:{band_h}:0:'min({scroll_dist},t*{scroll_dist}/{safe_dur:.3f})'[scr];"
            f"[bg][scr]overlay=0:{band_y},fps={fps},format=yuv420p[vout]"
        )

        subprocess.run([
            "ffmpeg", "-y",
            "-loop", "1", "-t", f"{safe_dur:.3f}", "-i", str(img_path),
            "-loop", "1", "-t", f"{safe_dur:.3f}", "-i", str(txt_png),
            "-filter_complex", vf,
            "-map", "[vout]",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
            "-an", str(clip_out)
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        clip_paths.append(clip_out)

    print("[VID] Concatenating clips & adding CTA + audio...", flush=True)
    concat_txt = clips_dir / "clips.txt"
    concat_txt.write_text("\n".join(f"file '{c.resolve()}'" for c in clip_paths), encoding="utf-8")
    raw_video = work_dir / "raw_video.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(raw_video)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )

    total_dur = max(8.0, sum(durations))
    cta_png = work_dir / "cta_card.png"
    cta_w, _ = _render_cta_card_png(lang, is_short, cta_png)
    cta_x = (w - cta_w) // 2
    cta_y = 1190 if is_short else 710
    cta_start = max(1.0, total_dur - 7.5)
    cta_fade_out = max(cta_start + 1.0, total_dur - 0.8)
    cta_delay_ms = int(cta_start * 1000)

    cta_sound = work_dir / "cta_sound.wav"
    _generate_pop_bell_sound(cta_sound)

    bgm = _pick_bgm()
    cta_filter = (
        f"[1:v]format=rgba,fade=t=in:st={cta_start:.2f}:d=0.6:alpha=1,fade=t=out:st={cta_fade_out:.2f}:d=0.6:alpha=1[cta];"
        f"[0:v][cta]overlay={cta_x}:{cta_y}:enable='between(t,{cta_start:.2f},{total_dur:.2f})'[vout]"
    )

    if bgm:
        cmd = [
            "ffmpeg", "-y",
            "-i", str(raw_video),
            "-loop", "1", "-t", f"{total_dur:.3f}", "-i", str(cta_png),
            "-i", str(narration_audio),
            "-stream_loop", "-1", "-i", str(bgm),
            "-i", str(cta_sound),
            "-filter_complex",
            f"{cta_filter};"
            f"[3:a]volume={bgm_volume}[bgm];"
            f"[4:a]adelay={cta_delay_ms}|{cta_delay_ms}[bell];"
            f"[2:a][bgm][bell]amix=inputs=3:duration=first:dropout_transition=2[aout]",
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-c:a", "aac", "-b:a", "192k", "-shortest", str(out_mp4)
        ]
    else:
        cmd = [
            "ffmpeg", "-y",
            "-i", str(raw_video),
            "-loop", "1", "-t", f"{total_dur:.3f}", "-i", str(cta_png),
            "-i", str(narration_audio),
            "-i", str(cta_sound),
            "-filter_complex",
            f"{cta_filter};"
            f"[3:a]adelay={cta_delay_ms}|{cta_delay_ms}[bell];"
            f"[2:a][bell]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-c:a", "aac", "-b:a", "192k", "-shortest", str(out_mp4)
        ]

    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"[VID] Built final video: {out_mp4}", flush=True)
