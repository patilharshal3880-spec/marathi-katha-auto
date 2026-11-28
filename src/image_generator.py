import os
import textwrap
import time
from pathlib import Path
from urllib.parse import quote
import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps


HF_MODELS = [
    "https://router.huggingface.co/hf-inference/models/stabilityai/stable-diffusion-3-medium-diffusers",
    "https://router.huggingface.co/hf-inference/models/stabilityai/stable-diffusion-xl-base-1.0",
]
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"}


def _find_font(size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansDevanagari-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for c in candidates:
        if os.path.exists(c):
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


def _fallback_scene_image(out_path: Path, width: int, height: int, seed_idx: int):
    palettes = [
        ((38, 22, 34), (112, 54, 42)),
        ((24, 34, 54), (78, 92, 118)),
        ((46, 30, 22), (140, 92, 48)),
    ]
    c1, c2 = palettes[seed_idx % len(palettes)]
    img = Image.new("RGB", (width, height), c1)
    draw = ImageDraw.Draw(img)
    for y in range(height):
        r = int(c1[0] + (c2[0] - c1[0]) * (y / height))
        g = int(c1[1] + (c2[1] - c1[1]) * (y / height))
        b = int(c1[2] + (c2[2] - c1[2]) * (y / height))
        draw.line([(0, y), (width, y)], fill=(r, g, b))
    img.save(out_path, "JPEG", quality=92)


def generate_scene_images(scenes: list, character_guide: str, mode: str, work_dir: Path) -> list[Path]:
    img_dir = work_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    hf_token = os.environ.get("HF_TOKEN", "")

    width, height = (1280, 720) if mode == "long" else (720, 1280)
    paths = []
    successful_ai_paths = []

    for idx, scene in enumerate(scenes, start=1):
        out_path = img_dir / f"scene_{idx:03d}.jpg"
        prompt = f"{scene['image_prompt']}. Characters: {character_guide}. Cinematic Indian storytelling art, warm emotional lighting, high detail, no text."
        saved = False

        # 1. Hugging Face Inference
        if hf_token:
            for hf_url in HF_MODELS:
                try:
                    resp = requests.post(
                        hf_url,
                        headers={"Authorization": f"Bearer {hf_token}"},
                        json={"inputs": prompt},
                        timeout=60,
                    )
                    if resp.status_code == 200 and resp.headers.get("content-type", "").startswith("image"):
                        out_path.write_bytes(resp.content)
                        saved = True
                        print(f"[IMG] HF generated scene {idx}")
                        break
                except Exception as exc:
                    print(f"[IMG] HF scene {idx} failed: {exc}")

        # 2. Pollinations.ai with 6s spacing & 4 retries
        if not saved:
            for attempt in range(4):
                try:
                    if idx > 1 or attempt > 0:
                        time.sleep(6 + attempt * 2)
                    pol_url = (
                        f"https://image.pollinations.ai/prompt/{quote(prompt)}"
                        f"?width={width}&height={height}&model=flux&nologo=true&seed={idx * 23 + attempt}"
                    )
                    resp = requests.get(pol_url, headers=HEADERS, timeout=90)
                    if resp.status_code == 200 and resp.headers.get("content-type", "").startswith("image") and len(resp.content) > 5000:
                        out_path.write_bytes(resp.content)
                        saved = True
                        print(f"[IMG] Pollinations generated scene {idx}")
                        break
                    print(f"[IMG] Pollinations scene {idx} attempt {attempt+1} status {resp.status_code}")
                except Exception as exc:
                    print(f"[IMG] Pollinations scene {idx} attempt {attempt+1} failed: {exc}")

        if saved:
            successful_ai_paths.append(out_path)
        elif successful_ai_paths:
            # Reuse an existing real AI scene image with mirror/crop variation instead of a blank color box!
            donor = successful_ai_paths[(idx - 1) % len(successful_ai_paths)]
            img = Image.open(donor).convert("RGB")
            if idx % 2 == 0:
                img = ImageOps.mirror(img)
            img.save(out_path, "JPEG", quality=92)
            print(f"[IMG] Reused AI scene variation for scene {idx}")
        else:
            print(f"[IMG] Using gradient fallback for scene {idx}")
            _fallback_scene_image(out_path, width, height, idx)

        paths.append(out_path)

    return paths


def generate_thumbnail(base_image: Path, headline: str, out_path: Path):
    img = Image.open(base_image).convert("RGBA").resize((1280, 720))
    overlay = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for x in range(720):
        alpha = int(210 * (1 - x / 720))
        draw.line([(x, 0), (x, 720)], fill=(12, 8, 14, alpha))
    combined = Image.alpha_composite(img, overlay).convert("RGB")
    draw = ImageDraw.Draw(combined)

    font = _find_font(68)
    wrapped = textwrap.wrap(headline.strip(), width=14)[:3]
    y = 190
    for line in wrapped:
        draw.text((64, y + 4), line, font=font, fill=(0, 0, 0))
        draw.text((60, y), line, font=font, fill=(255, 224, 102))
        y += 95

    combined.save(out_path, "JPEG", quality=94)
