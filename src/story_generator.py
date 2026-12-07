import datetime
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


def _get_today_theme(config: dict) -> str:
    ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    weekday_key = str(datetime.datetime.now(ist).weekday())  # 0=Mon .. 6=Sun
    weekly = config.get("weekly_themes", {})
    if weekday_key in weekly:
        return weekly[weekday_key]
    themes = config.get("story_themes", [])
    return themes[int(weekday_key) % len(themes)] if themes else "Dramatic Marathi emotional serial story"


def generate_story(config: dict, mode: str = "long", generic: bool = False) -> dict:
    api_key = os.environ["GEMINI_API_KEY"]
    client = genai.Client(api_key=api_key)

    lang = config.get("language", "marathi").lower()
    target_chars = int(
        config.get("long_target_chars", 9000)
        if mode == "long"
        else config.get("short_target_chars", 850)
    )
    scene_sec = int(config.get("scene_interval_seconds", 18))
    today_theme = _get_today_theme(config)

    history_path = Path("history.json")
    history = json.loads(history_path.read_text(encoding="utf-8")) if history_path.exists() else {"used_titles": []}
    used_titles = history.get("used_titles", [])[-25:]

    analytics_path = Path("analytics_insights.json")
    insights = json.loads(analytics_path.read_text(encoding="utf-8")) if analytics_path.exists() else {}

    long_story_path = Path("latest_long_story.json")
    latest_long = json.loads(long_story_path.read_text(encoding="utf-8")) if long_story_path.exists() else {}

    lang_label = {"marathi": "Marathi (मराठी)", "hindi": "Hindi (हिंदी)", "english": "English"}.get(lang, "Marathi")
    approx_scenes = 34 if mode == "long" else 6

    synergy_block = ""
    if mode == "short" and not generic and latest_long.get("title"):
        synergy_block = f"""
IMPORTANT — RELATED LONG VIDEO SYNERGY:
Create this Short as an intense, curiosity-driven TEASER / PART of this ongoing Long Story on our channel so viewers who click the Related Video link get this exact full story:
Long Story Title: {latest_long.get("title")}
Characters: {latest_long.get("character_guide", "")}
Story Summary/Context: {latest_long.get("summary", "")}
Pick a gripping turning point or dramatic clash from this story and stop right before the big reveal!
"""

    if mode == "short" and generic:
        cta_instruction = f"""
7. STANDALONE SHORT RULE (in {lang_label}):
Follow TODAY'S MANDATORY GENRE ({today_theme}). Tell a COMPLETE, fast-paced, high-drama 45-55 second story starting directly with an explosive hook in sentence 1 and ending with a sharp twist. End by inviting viewers to Like and Subscribe.
"""
    elif mode == "short":
        cta_instruction = f"""
7. PSYCHOLOGICAL CTA IN LAST SCENE (in {lang_label}):
Open with a punchy 3-second hook, build rapid tension, stop on a nail-biting cliffhanger, and naturally speak a compelling Call-To-Action making the viewer curious enough to click the Related Video link below to hear the full story, plus Like and Subscribe.
"""
    else:
        cta_instruction = f"""
7. LONG VIDEO HIGH-RETENTION SERIAL HOOKS & CTAs (in {lang_label}):
- TODAY'S MANDATORY GENRE: {today_theme}. Stick 100% to this genre! (For Crime Thriller or Horror, keep it intensely suspenseful, psychological, and YouTube policy-safe — NO graphic gore or explicit violence.)
- SCENE 1 (EXPLOSIVE COLD OPEN + OPEN LOOP): Jump straight into the middle of action, crisis, confrontation, or eerie mystery (e.g., an insult in front of guests, a midnight phone call, a shocking betrayal, or a haunted knock). NEVER start slow ("एका गावात...", "नमस्कार मित्रांनो", or calm background setup). End Scene 1 with a 1-line Open Loop teasing what will shatter everyone within 24 hours.
- FAST PACING: Keep sentences crisp and punchy. Cut slow filler descriptions. Introduce a fresh twist, clue, or emotional shift every 4-5 scenes so watch-time stays high.
- EARLY/MID TWIST HOOK (around scene 7-8): Right after the first big twist, weave in 2-3 fast questions in the narrator's voice: "आता पुढे काय घडेल? यामागे नक्की कोणाचा हात असेल? तुमचा अंदाज खाली कमेंटमध्ये लिहा आणि शेवटपर्यंत नक्की पहा!"
- MORAL DILEMMA COMMENT CTA (around scene 20-22): Pause briefly at a tense decision point and ask viewers directly using character names with an easy 1-word answer: "तुमच्या मते या ठिकाणी [पात्राचे नाव] यांनी माफ करावं की धडा शिकवावा? तुमचं मत 'हो' किंवा 'नाही' कमेंटमध्ये नक्की कळवा!"
- CLIMAX & SUBSCRIBE CTA: Deliver a satisfying serial-style payoff / poetic justice twist, then close with: "अशाच रोजच्या नव्या आणि थरारक कथांसाठी व्हिडिओला लाईक करून चॅनेलला आत्ताच सबस्क्राईब करा!"
"""

    prompt = f"""
You are a master dramatic Indian serial-style storyteller for YouTube (fast-paced, gripping, high-retention audio drama — completely clean and YouTube policy-safe).
Language: {lang_label}
Mode: {"Long-form fast-paced serial story (~12-14 minutes)" if mode == "long" else ("Standalone complete YouTube Short (~45-55s)" if generic else "YouTube Short teaser (~45-55s)")}
Target total narration length: approximately {target_chars} characters.
Number of visual scenes: {approx_scenes} (each scene ~{scene_sec}s in long or ~8s in short).

TODAY'S MANDATORY GENRE / THEME: {today_theme}
Avoid repeating these recent titles/plots: {json.dumps(used_titles, ensure_ascii=False)}
Weekly winning themes/insights: {json.dumps(insights, ensure_ascii=False)}
{synergy_block}

STRICT RULES:
1. Keep the pace FAST, cinematic, and emotionally gripping from the very first word.
2. Use pure, natural, everyday conversational {lang_label} that sounds smooth when spoken aloud. NEVER invent awkward or broken words.
3. For EVERY scene, provide `image_prompt` (detailed English cinematic Indian illustration prompt matching the genre mood — dramatic, thriller, or eerie — NO text) AND `stock_query` (3-4 simple English keywords that MUST include the word "indian", e.g. "indian police night street", "indian couple argument", "spooky old indian house").
4. Craft a high-CTR, curiosity-driven `title` (max 90 chars) and punchy thumbnail hooks (`thumbnail_badge` 2-4 words + `thumbnail_text` 3-5 words).
5. Return ONLY valid JSON with this exact schema:
{{
  "title": "High-CTR dramatic title in {lang_label} (max 90 chars)",
  "thumbnail_badge": "2-4 punchy words in {lang_label} for red top badge",
  "thumbnail_text": "3-5 bold words in {lang_label} for yellow main headline",
  "description": "2-3 sentence dramatic summary + 4 hashtags in {lang_label}",
  "tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6", "tag7", "tag8"],
  "character_guide": "Consistent visual description of main Indian characters in English",
  "summary": "3-4 sentence plot summary for future Shorts teaser generation",
  "scenes": [
    {{
      "scene_id": 1,
      "narration": "Narration text in {lang_label}",
      "image_prompt": "Cinematic Indian storytelling illustration matching this exact scene, dramatic lighting, expressive Indian faces, no text",
      "stock_query": "3-4 English keywords including indian"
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
            print(f"[STORY] Generating {mode} story ({today_theme[:30]}...) with {model_name} (attempt {idx})...", flush=True)
            resp = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.88, response_mime_type="application/json"),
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
