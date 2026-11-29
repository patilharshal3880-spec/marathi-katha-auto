import os
import textwrap
import time
from pathlib import Path
from urllib.parse import quote
import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps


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


def _try_pixabay(query: str, is_short: bool, out_path: Path) -> bool:
    key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not key:
        return False
    try:
        orient = "vertical" if is_short else "horizontal"
        resp = requests.get(
            "https://pixabay.com/api/",
            params={"key": key, "q": query[:95], "image_type": "photo", "orientation": orient, "per_page": 5, "safesearch": "true"},
            timeout=20,
        )
        hits = resp.json().get("hits", [])
        if hits:
            img_url = hits[0].get("largeImageURL") or hits[0].get("webformatURL")
            if img_url:
                img_resp = requests.get(img_url, timeout=25)
                if img_resp.status_code == 200 and len(img_resp.content) > 5000:
                    out_path.write_bytes(img_resp.content)
                    return True
    except Exception as exc:
        print(f"[IMG] Pixabay failed: {exc}", flush=True)
    return False


def _try_unsplash(query: str, is_short: bool, out_path: Path) -> bool:
    key = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
    if not key:
        return False
    try:
        orient = "portrait" if is_short else "landscape"
        resp = requests.get(
            "https://api.unsplash.com/search/photos",
            headers={"Authorization": f"Client-ID {key}"},
            params={"query": query[:95], "orientation": orient, "per_page": 5},
            timeout=20,
        )
        results = resp.json().get("results", [])
        if results:
            img_url = results[0].get("urls", {}).get("regular")
            if img_url:
                img_resp = requests.get(img_url, timeout=25)
                if img_resp.status_code == 200 and len(img_resp.content) > 5000:
                    out_path.write_bytes(img_resp.content)
                    return True
    except Exception as exc:
        print(f"[IMG] Unsplash failed: {exc}", flush=True)
    return False


def generate_scene_images(scenes: list, character_guide: str, mode: str, work_dir: Path) -> list[Path]:
    img_dir = work_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    is_short = (mode == "short")
    width, height = (720, 1280) if is_short else (1280, 720)

    paths = []
    successful_paths = []

    for idx, scene in enumerate(scenes, start=1):
        out_path = img_dir / f"scene_{idx:03d}.jpg"
        prompt = f"{scene['image_prompt']}. Characters: {character_guide}. Cinematic Indian storytelling art, warm emotional lighting, high detail, no text."
        stock_q = scene.get("stock_query") or " ".join(scene["image_prompt"].split()[:5])
        saved = False

        # 1. Pollinations.ai
        for attempt in range(2):
            try:
                if idx > 1 or attempt > 0:
                    time.sleep(3)
                pol_url = (
                    f"https://image.pollinations.ai/prompt/{quote(prompt)}"
                    f"?width={width}&height={height}&model=flux&nologo=true&seed={idx * 23 + attempt}"
                )
                resp = requests.get(pol_url, headers=HEADERS, timeout=30)
                if resp.status_code == 200 and resp.headers.get("content-type", "").startswith("image") and len(resp.content) > 5000:
                    out_path.write_bytes(resp.content)
                    saved = True
                    print(f"[IMG] Pollinations generated scene {idx}", flush=True)
                    break
            except Exception as exc:
                print(f"[IMG] Pollinations scene {idx} attempt {attempt+1} failed: {exc}", flush=True)

        # 2. Pixabay HD stock backup
        if not saved and _try_pixabay(stock_q, is_short, out_path):
            saved = True
            print(f"[IMG] Pixabay fetched scene {idx} ({stock_q})", flush=True)

        # 3. Unsplash HD stock backup
        if not saved and _try_unsplash(stock_q, is_short, out_path):
            saved = True
            print(f"[IMG] Unsplash fetched scene {idx} ({stock_q})", flush=True)

        # 4. Reuse previous real scene variation instead of blank gradient
        if saved:
            successful_paths.append(out_path)
        elif successful_paths:
            donor = successful_paths[(idx - 1) % len(successful_paths)]
            img = Image.open(donor).convert("RGB")
            if idx % 2 == 0:
                img = ImageOps.mirror(img)
            img.save(out_path, "JPEG", quality=92)
            print(f"[IMG] Reused real image variation for scene {idx}", flush=True)
        else:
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
