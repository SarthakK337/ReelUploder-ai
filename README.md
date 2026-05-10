# ReelUploader-AI

Automated upload pipeline for Instagram Reels and YouTube Shorts with AI-generated captions, descriptions, and metadata powered by Google Gemini.

---

## Pipelines

### Instagram (`instagram/`)

| Script | Method | Best for |
|---|---|---|
| `uploader.py` | instagrapi (session-based) | Batch uploading a folder of reels with AI captions |
| `graph_uploader.py` | Facebook Graph API | CSV-driven uploads with clip metadata, requires public video URL |

### YouTube (`youtube/`)

| Script | Method | Best for |
|---|---|---|
| `uploader.py` | Batch folder upload | Upload all videos in a folder with AI-generated metadata |
| `csv_uploader.py` | CSV-driven CLI | Upload with per-clip metadata (headline, thumbnail), CLI args |

---

## Setup

```bash
git clone <repo-url>
cd ReelUploader-AI
python -m venv venv
venv\Scripts\activate      # Windows
pip install -r requirements.txt
cp .env.example .env
# Fill in your credentials in .env
```

Also requires **ffmpeg** on your system PATH (used for video duration checks).

---

## Usage

### Instagram — folder batch uploader
```bash
python instagram/uploader.py
# Reads INSTAGRAM_USERNAME, INSTAGRAM_PASSWORD, REELS_FOLDER_PATH from .env
```

### Instagram — Graph API (CSV-driven)
```bash
python instagram/graph_uploader.py \
  --clips_folder path/to/clips \
  --metadata_csv path/to/metadata.csv \
  --public_url https://your-cdn.com/videos/
```

### YouTube — folder batch uploader
```bash
python youtube/uploader.py
# Reads VIDEO_FOLDER_PATH and CLIENT_SECRETS_FILE from .env
```

### YouTube — CSV-driven with thumbnails
```bash
python youtube/csv_uploader.py \
  --clips_folder path/to/clips \
  --metadata_csv path/to/metadata.csv \
  --thumbnails_folder path/to/thumbnails \
  --privacy public
```

---

## CSV Format

Both CSV-driven scripts expect this format:

| Clip No. | Headline | Start Time | End Time | Duration |
|---|---|---|---|---|
| 1 | Epic battle scene | 00:01:23 | 00:01:45 | 22s |

---

## Environment Variables

| Variable | Used by |
|---|---|
| `GOOGLE_API_KEY` | All scripts (Gemini AI) |
| `INSTAGRAM_USERNAME` | `instagram/uploader.py` |
| `INSTAGRAM_PASSWORD` | `instagram/uploader.py` |
| `REELS_FOLDER_PATH` | `instagram/uploader.py` |
| `INSTAGRAM_USER_ID` | `instagram/graph_uploader.py` |
| `INSTAGRAM_ACCESS_TOKEN` | `instagram/graph_uploader.py` |
| `CLIENT_SECRETS_FILE` | Both YouTube scripts |
| `VIDEO_FOLDER_PATH` | `youtube/uploader.py` |

See `.env.example` for full details.

---

## Stack

- **AI:** Google Gemini 2.5 Flash (captions, descriptions, metadata)
- **Instagram:** instagrapi / Facebook Graph API v19.0
- **YouTube:** YouTube Data API v3
- **Auth:** OAuth 2.0 (YouTube), session JSON (Instagram)
