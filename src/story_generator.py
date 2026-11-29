import json
import os
import re
import time
from pathlib import Path
from google import genai
from google.genai import types


def _clean_json(text: str) -> dict:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if m:
        text = m.group(1)
    return json.loads(text)


def generate_story(config: dict, mode: str = "long", generic: bool = False) -> dict:
    api_key = os.environ["GEMINI_API_KEY"]
    client = genai.Client(api_key=api_key)

    lang = config.get("language", "marathi").lower()
    target_chars = int(
        config.get("long_target_chars", 11500)
        if mode == "long"
        else config.get("short_target_chars", 850)
    )
    scene_sec = int(config.get("scene_interval_seconds", 25))

    history_path = Path("history.json")
    history = json.loads(history_path.read_text(encoding="utf-8")) if history_path.exists() else {"used_titles": []}
    used_titles = history.get("used_titles", [])[-25:]

    analytics_path = Path("analytics_insights.json")
    insights = json.loads(analytics_path.read_text(encoding="utf-8")) if analytics_path.exists() else {}

    long_story_path = Path("latest_long_story.json")
    latest_long = json.loads(long_story_path.read_text(encoding="utf-8")) if long_story_path.exists() else {}

    lang_label = {"marathi": "Marathi (मराठी)", "hindi": "Hindi (हिंदी)", "english": "English"}.get(lang, "Marathi")
    approx_scenes = 28 if mode == "long" else 6

    synergy_block = ""
    if mode == "short" and not generic and latest_long.get("title"):
        synergy_block = f"""
IMPORTANT — RELATED LONG VIDEO SYNERGY:
Create this Short as an intense, curiosity-driven TEASER / PART of this ongoing Long Story on our channel so viewers who click the Related Video link get this exact full story:
Long Story Title: {latest_long.get("title")}
Characters: {latest_long.get("character_guide", "")}
Story Summary/Context: {latest_long.get("summary", "")}
Pick a gripping turning point or suspenseful moment from this story and stop right before the big reveal!
"""

    if mode == "short" and generic:
        cta_instruction = f"""
6. SUNDAY STANDALONE SHORT RULE (in {lang_label}):
Tell a COMPLETE, self-contained, deeply touching 45-55 second moral story with a satisfying twist/moral at the end (NOT linked to any long video). End by asking viewers to Like and Subscribe for more heartfelt stories.
"""
    elif mode == "short":
        cta_instruction = f"""
6. PSYCHOLOGICAL CTA IN LAST SCENE (in {lang_label}):
End on a nail-biting cliffhanger, then naturally speak a compelling Call-To-Action that makes the viewer curious enough to click the link below to hear the full story, and invite them to Like and Subscribe if the story touched their heart.
"""
    else:
        cta_instruction = f"""
6. LONG VIDEO ENGAGEMENT CTA (in {lang_label}):
Start immediately with a 25-30 second suspense hook. End with a heartfelt moral takeaway and invite viewers to Like, comment their thoughts, and Subscribe.
"""

    prompt = f"""
You are a master emotional & moral storyteller for YouTube (style similar to 'Kahaniyan 2.O', clean family-friendly, deeply touching, with a strong emotional twist).
Language: {lang_label}
Mode: {"Long-form story (~12-18 minutes)" if mode == "long" else ("Standalone complete YouTube Short (~45-55s)" if generic else "YouTube Short teaser (~45-55s)")}
Target total narration length: approximately {target_chars} characters.
Number of visual scenes: {approx_scenes} (each scene ~{scene_sec}s in long or ~8s in short).

Avoid repeating these recent titles/plots: {json.dumps(used_titles, ensure_ascii=False)}
Weekly winning themes/insights: {json.dumps(insights, ensure_ascii=False)}
Suggested theme pool: {json.dumps(config.get("story_themes", []), ensure_ascii=False)}
{synergy_block}

STRICT RULES:
1. Start immediately with a gripping SUSPENSE HOOK in scene 1 (NO "Namaskar mitranno" or generic greeting).
2. Keep dialogue natural, emotional, and culturally grounded.
3. For EVERY scene, provide `image_prompt` (detailed English cinematic prompt, NO text) AND `stock_query` (2-4 simple English keywords like "sad indian woman home", "rainy window night", "old man hospital" for stock photo backup).
4. Return ONLY valid JSON with this exact schema:
{{
  "title": "Compelling title in {lang_label} (max 90 chars)",
  "thumbnail_text": "3-4 punchy words in {lang_label} for thumbnail",
  "description": "2-3 sentence summary + moral + 4 hashtags in {lang_label}",
  "tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6", "tag7", "tag8"],
  "character_guide": "Consistent visual description of main characters in English",
  "summary": "3-4 sentence plot summary for future Shorts teaser generation",
  "scenes": [
    {{
      "scene_id": 1,
      "narration": "Narration text in {lang_label}",
      "image_prompt": "Cinematic Indian storytelling illustration matching this exact scene, warm lighting, expressive faces, no text",
      "stock_query": "2-4 English keywords for stock photo"
    }}
  ]
}}
{cta_instruction}
"""

    attempts = [
        ("gemini-3.8-flash", 10),
        ("gemini-3.8-flash", 15),
        ("gemini-3.8-flash", 0),
        ("gemini-3.6-flash", 10),
        ("gemini-3.5-flash-lite", 0),
    ]

    last_err = None
    for idx, (model_name, wait_sec) in enumerate(attempts, start=1):
        try:
            print(f"[STORY] Generating {mode} story with {model_name} (attempt {idx})...", flush=True)
            resp = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.85, response_mime_type="application/json"),
            )
            data = _clean_json(resp.text)
            if not data.get("scenes"):
                raise ValueError("Gemini returned empty scenes list.")
            print(f"[STORY] Ready: {data['title']} ({len(data['scenes'])} scenes)", flush=True)
            return data
        except Exception as exc:
            last_err = exc
            print(f"[STORY] {model_name} attempt {idx} failed: {exc}", flush=True)
            if wait_sec > 0:
                time.sleep(wait_sec)

    raise RuntimeError(f"Story generation failed across all fallback models: {last_err}")
