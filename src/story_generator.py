import json
import os
import re
from pathlib import Path
from google import genai
from google.genai import types


CTA_BY_LANG = {
    "marathi": "अशाच हृदयस्पर्शी कथांसाठी चॅनेलला नक्की Subscribe करा, आणि ही संपूर्ण कथा पाहण्यासाठी खाली दिलेल्या लिंकवर क्लिक करा!",
    "hindi": "ऐसी ही दिल छू लेने वाली कहानियों के लिए चैनल को Subscribe करें, और पूरी कहानी देखने के लिए नीचे दिए गए लिंक पर क्लिक करें!",
    "english": "Subscribe for more touching stories, and click the link below to watch the full story!",
}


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
    approx_scenes = 28 if mode == "long" else 6

    short_rule = ""
    if mode == "short":
        cta_text = CTA_BY_LANG.get(lang, CTA_BY_LANG["marathi"])
        short_rule = f"""
6. SHORT VIDEO CTA RULE: Build intense suspense and end on an emotional cliffhanger. In the VERY LAST scene, end the narration with this exact call-to-action: "{cta_text}"
"""

    prompt = f"""
You are an expert emotional & moral storyteller for YouTube (style similar to 'Kahaniyan 2.O', clean family-friendly, deeply touching, with a strong moral twist).
Language: {lang_label}
Mode: {"Long-form story (~12-18 minutes)" if mode == "long" else "YouTube Short (~45-55 seconds suspense cliffhanger)"}
Target total narration length: approximately {target_chars} characters.
Number of visual scenes: {approx_scenes} (each scene ~{scene_sec}s in long or ~8s in short so visuals change smoothly).

Avoid repeating these recent titles/plots: {json.dumps(used_titles, ensure_ascii=False)}
Weekly winning themes/insights: {json.dumps(insights, ensure_ascii=False)}
Suggested theme pool: {json.dumps(config.get("story_themes", []), ensure_ascii=False)}

STRICT RULES:
1. Start immediately with a gripping SUSPENSE HOOK in scene 1 (NO "Namaskar mitranno" or generic intro).
2. Keep dialogue natural, emotional, and culturally grounded. End long stories with a heartfelt moral takeaway.
3. For EVERY scene, write a highly specific English `image_prompt` that visually depicts the EXACT moment, setting, facial expression, and action in that scene (Indian middle-class home, village, hospital, rain, temple, etc. — NO text/words in image_prompt) keeping the same character appearance from `character_guide`.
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
      "image_prompt": "Cinematic Indian storytelling illustration matching this exact scene, warm lighting, expressive faces, no text"
    }}
  ]
}}
{short_rule}
"""
    resp = client.models.generate_content(
        model="gemini-3.8-flash",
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
