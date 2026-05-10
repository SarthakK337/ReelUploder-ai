import os
import sys
import argparse
import csv
import re
from dotenv import load_dotenv
from google import genai
from google.genai.types import GenerateContentConfig, Modality
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

load_dotenv()

# Constants
CLIENT_SECRETS_FILE = os.getenv("CLIENT_SECRETS_FILE", "client_secrets.json")
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
THUMBNAIL_EXTS = ['.jpg', '.jpeg', '.png']

GEMINI_API_KEY = os.getenv("GOOGLE_API_KEY")
genai_client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None


def get_authenticated_service():
    flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRETS_FILE, SCOPES)
    credentials = flow.run_local_server()
    return build("youtube", "v3", credentials=credentials)


def initialize_upload(youtube, file, title, description, tags, category_id, privacy_status):
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": category_id
        },
        "status": {"privacyStatus": privacy_status}
    }
    media = MediaFileUpload(file, chunksize=-1, resumable=True, mimetype="video/*")
    request = youtube.videos().insert(part=','.join(body.keys()), body=body, media_body=media)
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"Uploaded {int(status.progress() * 100)}%")
    print(f"Upload Complete: https://youtu.be/{response['id']}")
    return response


def set_thumbnail(youtube, video_id, thumbnail_path):
    try:
        request = youtube.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(thumbnail_path))
        request.execute()
        print(f"Thumbnail set: {thumbnail_path}")
    except Exception as e:
        print(f"Error setting thumbnail: {e}")


def extract_metadata(filename):
    metadata = {'season': '?', 'episode': '?', 'clip': '?'}
    try:
        season_match = re.search(r'Season\.(\d+)', filename)
        episode_match = re.search(r'S(\d+)E(\d+)', filename, re.IGNORECASE)
        clip_match = re.search(r'clip_(\d+)', filename, re.IGNORECASE)
        if season_match:
            metadata['season'] = season_match.group(1)
        if episode_match:
            metadata['episode'] = episode_match.group(2)
        if clip_match:
            metadata['clip'] = clip_match.group(1)
    except Exception as e:
        print(f"Metadata extraction error: {e}")
    return metadata


def load_metadata(csv_path):
    metadata = {}
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                clip_no = int(row['Clip No.'])
                metadata[clip_no] = {
                    'headline': row['Headline'],
                    'start_time': row['Start Time'],
                    'end_time': row['End Time'],
                    'duration': row['Duration']
                }
            except (ValueError, KeyError) as e:
                print(f"Error processing row: {row} - {str(e)}")
    return metadata


def generate_description(file_metadata, headline, base_desc):
    season = file_metadata['season']
    episode = file_metadata['episode']
    clip = file_metadata['clip']
    clip_id = f"AOT S{season} E{episode} C{clip}"

    if genai_client:
        prompt = f"""
        Create an engaging YouTube description for an Attack on Titan clip.
        Clip Identifier: {clip_id}
        The Scene: "{headline}"

        Requirements:
        1. Start with the clip identifier in bold (**{clip_id}**)
        2. Follow with a catchy 1-2 sentence hook about the scene
        3. Include 3-5 relevant emojis
        4. Add 15-20 popular hashtags including #AttackOnTitan #AOT #Anime
        """
        try:
            response = genai_client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
                config=GenerateContentConfig(response_modalities=[Modality.TEXT]))
            parts = [p.text for p in response.candidates[0].content.parts if p.text]
            return "\n".join(parts)
        except Exception as e:
            print(f"Gemini description generation failed: {e}")

    return f"{base_desc}\n**{clip_id}**: {headline}\n\n#AttackOnTitan #AOT #Anime #Shorts"


def find_thumbnail(thumbnails_folder, clip_num):
    base_name = f"clip_{clip_num}"
    for ext in THUMBNAIL_EXTS:
        for pattern in [base_name, f"{base_name}.thumb"]:
            path = os.path.join(thumbnails_folder, pattern + ext)
            if os.path.isfile(path):
                return path
    return None


def main():
    parser = argparse.ArgumentParser(description="Upload YouTube Shorts with CSV metadata and AI descriptions.")
    parser.add_argument("--clips_folder", required=True, help="Folder containing video clips")
    parser.add_argument("--thumbnails_folder", default="", help="Folder containing thumbnail images (optional)")
    parser.add_argument("--metadata_csv", required=True, help="CSV file with clip metadata")
    parser.add_argument("--base_description", default="", help="Base description prefix for all videos")
    parser.add_argument("--tags", default="#shorts,#anime", help="Comma-separated tags")
    parser.add_argument("--category_id", default="22", help="YouTube category ID (default: 22 = People & Blogs)")
    parser.add_argument("--privacy", default="private", choices=["public", "private", "unlisted"])
    args = parser.parse_args()

    csv_metadata = load_metadata(args.metadata_csv)
    if not csv_metadata:
        print("No valid metadata found. Exiting.")
        return

    youtube = get_authenticated_service()

    clip_files = []
    for fname in os.listdir(args.clips_folder):
        if not fname.lower().endswith(('.mp4', '.mov', '.mkv', '.avi')):
            continue
        file_metadata = extract_metadata(fname)
        if file_metadata['clip'] == '?':
            print(f"Skipping {fname}: Couldn't extract clip number")
            continue
        try:
            clip_num = int(file_metadata['clip'])
        except ValueError:
            continue
        clip_files.append((clip_num, file_metadata, fname))

    clip_files.sort(key=lambda x: x[0])

    for clip_num, file_metadata, fname in clip_files:
        if clip_num not in csv_metadata:
            print(f"Skipping {fname}: No metadata for clip {clip_num}")
            continue

        clip_meta = csv_metadata[clip_num]
        title = f"AOT S{file_metadata['season']}E{file_metadata['episode']} C{clip_num}: {clip_meta['headline']}"
        description = generate_description(file_metadata, clip_meta['headline'], args.base_description)
        tags = [t.strip() for t in args.tags.split(',')]
        filepath = os.path.join(args.clips_folder, fname)

        print(f"\nUploading Clip {clip_num}: {title}")
        response = initialize_upload(youtube, filepath, title, description, tags, args.category_id, args.privacy)
        video_id = response['id']

        if args.thumbnails_folder:
            thumbnail_path = find_thumbnail(args.thumbnails_folder, clip_num)
            if thumbnail_path:
                set_thumbnail(youtube, video_id, thumbnail_path)


if __name__ == '__main__':
    main()
