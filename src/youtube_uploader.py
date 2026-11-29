import datetime
import os
import time
from pathlib import Path
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload


def _next_publish_iso_utc(ist_hhmm: str) -> str:
    ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    now_ist = datetime.datetime.now(ist)
    hh, mm = map(int, ist_hhmm.split(":"))
    target_ist = now_ist.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if target_ist <= now_ist + datetime.timedelta(minutes=20):
        target_ist += datetime.timedelta(days=1)
    return target_ist.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_youtube_client():
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YOUTUBE_CLIENT_ID"],
        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
        scopes=["https://www.googleapis.com/auth/youtube.force-ssl"],
    )
    return build("youtube", "v3", credentials=creds)


def upload_video(
    video_path: Path,
    thumbnail_path: Path | None,
    title: str,
    description: str,
    tags: list[str],
    publish_ist: str,
    is_short: bool = False,
) -> str:
    youtube = get_youtube_client()
    if is_short and "#Shorts" not in title:
        title = f"{title[:88]} #Shorts"

    body = {
        "snippet": {
            "title": title[:100],
            "description": description,
            "tags": tags[:15],
            "categoryId": "24",
            "defaultLanguage": "mr",
        },
        "status": {
            "privacyStatus": "private",
            "publishAt": _next_publish_iso_utc(publish_ist),
            "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": True,
        },
    }

    media = MediaFileUpload(str(video_path), chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    retries = 0
    while response is None:
        try:
            _, response = request.next_chunk()
        except Exception as exc:
            retries += 1
            if retries > 5:
                raise
            print(f"[YT] Upload chunk retry {retries}/5 after error: {exc}", flush=True)
            time.sleep(5 * retries)

    video_id = response["id"]
    if thumbnail_path and thumbnail_path.exists() and not is_short:
        youtube.thumbnails().set(
            videoId=video_id,
            media_body=MediaFileUpload(str(thumbnail_path), mimetype="image/jpeg")
        ).execute()

    print(f"[YT] Uploaded & scheduled video ID: {video_id}", flush=True)
    return video_id
