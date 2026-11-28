import json
import os
import re
from pathlib import Path
from google import genai
from google.genai import types


def _clean_json(text: str) -> dict:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if m:
        text = m.group(1)
    return json.loads(text)


def generate_story(config: dict, mode: str = "long") -> dict:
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

    lang_label = {"marathi": "Marathi (मराठी)", "hindi": "Hindi (हिंदी)", "english": "English"}.get(lang, "Marathi")
    approx_scenes = max(4, 28 if mode == "long" else 4)

    prompt = f"""
You are an expert emotional & moral storyteller for YouTube (style similar to 'Kahaniyan 2.O', clean family-friendly, deeply touching, with a strong moral twist).
Language: {lang_label}
Mode: {"Long-form story (~12-18 minutes)" if mode == "long" else "YouTube Short (~45-55 seconds suspense cliffhanger)"}
Target total narration length: approximately {target_chars} characters.
Number of visual scenes: {approx_scenes} (each scene ~{scene_sec} seconds of narration so visuals change regularly).

Avoid repeating these recent titles/plots: {json.dumps(used_titles, ensure_ascii=False)}
Weekly winning themes/insights to lean into if relevant: {json.dumps(insights, ensure_ascii=False)}
Suggested theme pool: {json.dumps(config.get("story_themes", []), ensure_ascii=False)}

STRICT RULES:
1. Start immediately with a gripping 25-30 second SUSPENSE HOOK in scene 1 (NO "Namaskar mitranno" or generic intro).
2. Keep dialogue natural, emotional, and culturally grounded. End with a clear, heartfelt moral takeaway.
3. For every scene, write an English `image_prompt` describing a realistic, cinematic Indian family/emotional illustration (NO text/words in image_prompt) keeping the same character appearance from `character_guide`.
4. Return ONLY valid JSON with this exact schema:
{{
  "title": "Compelling title in {lang_label} (max 90 chars)",
  "thumbnail_text": "3-4 punchy words in {lang_label} for thumbnail",
  "description": "2-3 sentence summary + moral + 4 hashtags in {lang_label}",
  "tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6", "tag7", "tag8"],
  "character_guide": "Consistent visual description of main characters in English",
  "scenes": [
    {{
      "scene_id": 1,
      "narration": "Narration text in {lang_label}",
      "image_prompt": "Cinematic illustration prompt in English, warm lighting, no text"
    }}
  ]
}}
"""
    resp = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.85,
            response_mime_type="application/json"
        ),
    )
    data = _clean_json(resp.text)
    if not data.get("scenes"):
        raise ValueError("Gemini returned empty scenes list.")
    return data
