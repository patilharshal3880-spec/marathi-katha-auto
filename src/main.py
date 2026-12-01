import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from story_generator import generate_story
from tts_engine import synthesize_scenes
from image_generator import generate_scene_images, generate_thumbnail
from video_builder import build_video
from youtube_uploader import upload_video
from weekly_analytics import run_weekly_analytics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["long", "short", "analytics"], required=True)
    parser.add_argument("--language", default="")
    parser.add_argument("--chars", type=int, default=0)
    parser.add_argument("--gender", default="")
    parser.add_argument("--publish-time", default="")
    parser.add_argument("--generic", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.mode == "analytics":
        run_weekly_analytics()
        return

    config = json.loads(Path("config.json").read_text(encoding="utf-8"))
    if args.language:
        config["language"] = args.language.lower()
    if args.chars > 0:
        key = "long_target_chars" if args.mode == "long" else "short_target_chars"
        config[key] = args.chars
    if args.gender:
        config["speaker_gender"] = args.gender.lower()

    lang = config.get("language", "marathi").lower()
    work_dir = Path("build") / args.mode
    work_dir.mkdir(parents=True, exist_ok=True)

    story = generate_story(config, mode=args.mode, generic=args.generic)
    durations, narration_mp3, _ = synthesize_scenes(story["scenes"], config, work_dir)
    img_paths = generate_scene_images(story["scenes"], story.get("character_guide", ""), args.mode, work_dir)

    thumb_path = work_dir / "thumbnail.jpg"
    if args.mode == "long":
        generate_thumbnail(img_paths[0], story.get("thumbnail_text", story["title"]), thumb_path, story.get("thumbnail_badge", ""))

    full_text = "\n\n".join(s["narration"].strip() for s in story["scenes"] if s.get("narration"))
    out_mp4 = work_dir / f"{args.mode}_final.mp4"
    build_video(
        img_paths, durations, narration_mp3, full_text, lang,
        args.mode, float(config.get("bgm_volume", 0.08)), out_mp4
    )

    if not args.dry_run:
        default_pub = config.get("publish_time_ist_long", "20:00") if args.mode == "long" else config.get("publish_time_ist_short", "11:30")
        pub_time = args.publish_time.strip() or default_pub
        upload_video(
            video_path=out_mp4,
            thumbnail_path=thumb_path if args.mode == "long" else None,
            title=story["title"],
            description=story["description"],
            tags=story.get("tags", []),
            publish_ist=pub_time,
            is_short=(args.mode == "short"),
        )

        hist_path = Path("history.json")
        hist = json.loads(hist_path.read_text(encoding="utf-8")) if hist_path.exists() else {"used_titles": []}
        hist.setdefault("used_titles", []).append(story["title"])
        hist_path.write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")

        if args.mode == "long":
            Path("latest_long_story.json").write_text(json.dumps({
                "title": story["title"],
                "character_guide": story.get("character_guide", ""),
                "summary": story.get("summary", ""),
            }, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
