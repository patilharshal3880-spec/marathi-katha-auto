import os
from pathlib import Path

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

VIDEO_PATH = Path(__file__).resolve().parent / "out" / "bhorghat_trial_1080x1920.mp4"


def main():
    if not VIDEO_PATH.exists():
        raise FileNotFoundError(f"Video not found: {VIDEO_PATH}")

    creds = Credentials(
        token=None,
        refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
        client_id=os.environ["YOUTUBE_CLIENT_ID"],
        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
        token_uri="https://oauth2.googleapis.com/token",
    )
    youtube = build("youtube", "v3", credentials=creds)

    body = {
        "snippet": {
            "title": "पुण्याच्या ट्रेनला मागे इंजिन का? | बोरघाट आणि बँकर इंजिन #Shorts [TRIAL]",
            "description": "कर्जत ते लोणावळा बोरघाटातील 1:37 चढ, ५ मजली इमारत तुलना, कपलरवरील ताण आणि वंदे भारत Distributed Power सिस्टीम — 2D Trial Demo (Unlisted).",
            "tags": ["bhorghat", "banker engine", "karjat lonavala", "vande bharat", "marathi facts", "shorts"],
            "categoryId": "27",
            "defaultLanguage": "mr",
            "defaultAudioLanguage": "mr",
        },
        "status": {
            "privacyStatus": "unlisted",  # STRICTLY UNLISTED FOR TRIAL
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(str(VIDEO_PATH), mimetype="video/mp4", chunksize=-1, resumable=True)
    req = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            print(f"Upload progress: {int(status.progress() * 100)}%")

    vid_id = resp["id"]
    print(f"UPLOADED (UNLISTED): https://youtu.be/{vid_id}")


if __name__ == "__main__":
    main()
