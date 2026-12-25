# 2D Trial Workflow — बोरघाट आणि बँकर इंजिन (Unlisted Only)

हा पॅकेज तुझ्या चालू `patilharshal3880-spec/marathi-katha-auto` रेपोमधील **कोणत्याही जुन्या फाईलला हात न लावता** स्वतंत्र ट्रायल म्हणून चालतो.

## काय समाविष्ट आहे?
- `.github/workflows/trial_bhorghat_2d.yml` — फक्त **मॅन्युअल (`workflow_dispatch`)** वर्कफ्लो (कोणतेही cron नाही).
- `trial_hyperframes/render_trial.py` — `Edge-TTS` (मराठी आवाज) + `WordBoundary / faster-whisper` (अचूक शब्द टायमिंग) + `Playwright Chromium` (1080×1920 @ 30fps रेंडर) + `FFmpeg` (`H.264 + AAC + हलका अ‍ॅम्बियंट साउंड`).
- `trial_hyperframes/index.html` — `Noto Sans Devanagari` सह 6 सीन्सचे क्लीन 2D मोशन-ग्राफिक्स टेम्पलेट.
- `trial_hyperframes/upload_unlisted.py` — फक्त **`privacyStatus: "unlisted"`** मध्ये YouTube वर अपलोड करतो (जर तू `upload_unlisted` टिक केलंस तरच!).

## कसं वापरायचं? (फक्त 3 सोप्या स्टेप्स)
1. या झिपमधले दोन्ही फोल्डर्स (`.github/workflows/trial_bhorghat_2d.yml` आणि `trial_hyperframes/`) तुझ्या **`marathi-katha-auto`** रेपोमध्ये अपलोड/कमिट कर.
2. GitHub → **Actions** → **"Trial - 2D HyperFrames Bhorghat Short (Unlisted)"** → **Run workflow** क्लिक कर.
   - `voice`: `mr-IN-ManoharNeural` (पुरुष आवाज) किंवा `mr-IN-AarohiNeural` (स्त्री आवाज) निवड.
   - `upload_unlisted`: आधी फक्त MP4 बघायचा असल्यास **False** ठेव; थेट YouTube वर Unlisted लिंक हवी असल्यास **True** ठेव (रेपोमधले आधीचे `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN` Secrets वापरले जातील).
3. ~3–6 मिनिटांत जॉब पूर्ण होईल → **Artifacts** मधून `bhorghat-2d-trial-short` MP4 डाऊनलोड कर (किंवा Unlisted लिंकवर बघ!).
