import datetime
import json
import os
from pathlib import Path
from google import genai
from google.genai import types
from youtube_uploader import get_youtube_client


def run_weekly_analytics():
    youtube = get_youtube_client()
    ch_resp = youtube.channels().list(part="contentDetails", mine=True).execute()
    uploads_pl = ch_resp["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]

    pl_resp = youtube.playlistItems().list(part="contentDetails", playlistId=uploads_pl, maxResults=15).execute()
    video_ids = [item["contentDetails"]["videoId"] for item in pl_resp.get("items", [])]
    if not video_ids:
        print("[ANALYTICS] No uploaded videos found yet.")
        return

    vids_resp = youtube.videos().list(part="snippet,statistics", id=",".join(video_ids)).execute()
    summary = []
    for v in vids_resp.get("items", []):
        stats = v.get("statistics", {})
        summary.append({
            "title": v["snippet"]["title"],
            "views": int(stats.get("viewCount", 0)),
            "likes": int(stats.get("likeCount", 0)),
            "comments": int(stats.get("commentCount", 0)),
        })

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    prompt = f"""
Analyze these recent YouTube story video stats and recommend the top 3 winning themes and 3 hook styles for next week.
Return JSON only: {{"top_themes": [...], "recommended_hooks": [...]}}
Stats: {json.dumps(summary, ensure_ascii=False)}
"""
    resp = client.models.generate_content(
        model="gemini-3.8-flash",
        contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )
    insights = json.loads(resp.text)
    insights["last_updated"] = datetime.datetime.utcnow().isoformat()
    Path("analytics_insights.json").write_text(json.dumps(insights, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[ANALYTICS] Updated analytics_insights.json")
