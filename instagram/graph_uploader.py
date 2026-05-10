import os
import sys
import argparse
import csv
import re
import time
import requests
import json
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

# Instagram Graph API Constants
INSTAGRAM_API_BASE = "https://graph.facebook.com/v19.0"
INSTAGRAM_CONTAINER_STATUS_POLL_INTERVAL = 5  # seconds
INSTAGRAM_CONTAINER_TIMEOUT = 600  # seconds


def extract_clip_number(filename):
    match = re.search(r'_clip_(\d+)(?:\.\w+)?$', filename)
    return int(match.group(1)) if match else None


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


def generate_instagram_caption(clip_num, base_caption, clip_meta):
    return (
        f"{base_caption}\n"
        f"Clip {clip_num}: {clip_meta['headline']}\n"
        f"#anime #aot #attackontitan #shorts #reels #manga"
    )


def create_instagram_container(ig_user_id, access_token, video_url, caption):
    url = f"{INSTAGRAM_API_BASE}/{ig_user_id}/media"
    params = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "access_token": access_token
    }
    try:
        response = requests.post(url, params=params)
        response.raise_for_status()
        container_id = response.json().get('id')
        print(f"Created container: {container_id}")
        return container_id
    except requests.exceptions.RequestException as e:
        print(f"Container creation failed: {str(e)}")
        print(f"Response: {response.text}")
        return None


def check_container_status(container_id, access_token):
    url = f"{INSTAGRAM_API_BASE}/{container_id}"
    params = {"fields": "status_code", "access_token": access_token}
    try:
        response = requests.get(url, params=params)
        response.raise_for_status()
        return response.json().get('status_code')
    except requests.exceptions.RequestException:
        return 'ERROR'


def publish_instagram_container(ig_user_id, access_token, container_id):
    start_time = time.time()
    while time.time() - start_time < INSTAGRAM_CONTAINER_TIMEOUT:
        status = check_container_status(container_id, access_token)
        if status == 'FINISHED':
            break
        elif status in ['ERROR', 'EXPIRED']:
            print(f"Container processing failed with status: {status}")
            return None
        print(f"Container status: {status} - waiting {INSTAGRAM_CONTAINER_STATUS_POLL_INTERVAL}s")
        time.sleep(INSTAGRAM_CONTAINER_STATUS_POLL_INTERVAL)
    else:
        print("Container processing timed out")
        return None

    url = f"{INSTAGRAM_API_BASE}/{ig_user_id}/media_publish"
    params = {"creation_id": container_id, "access_token": access_token}
    try:
        response = requests.post(url, params=params)
        response.raise_for_status()
        return response.json().get('id')
    except requests.exceptions.RequestException as e:
        print(f"Publishing failed: {str(e)}")
        print(f"Response: {response.text}")
        return None


def main():
    parser = argparse.ArgumentParser(description="Upload Instagram Reels via Graph API with CSV metadata.")
    parser.add_argument("--clips_folder", required=True, help="Folder containing video clips")
    parser.add_argument("--metadata_csv", required=True, help="CSV file with clip metadata (Clip No., Headline, Start Time, End Time, Duration)")
    parser.add_argument("--base_caption", default="", help="Base caption prefix for all videos")
    parser.add_argument("--ig_user_id", default=os.getenv("INSTAGRAM_USER_ID", ""), help="Instagram Business User ID")
    parser.add_argument("--access_token", default=os.getenv("INSTAGRAM_ACCESS_TOKEN", ""), help="Facebook Graph API Access Token")
    parser.add_argument("--public_url", required=True, help="Public base URL where videos are hosted (e.g. Google Drive, CDN)")
    parser.add_argument("--privacy", default="PUBLISHED", choices=["PUBLISHED", "DRAFT"])
    args = parser.parse_args()

    if not args.access_token:
        print("Error: access_token is required. Set INSTAGRAM_ACCESS_TOKEN in .env or pass --access_token.")
        sys.exit(1)

    metadata = load_metadata(args.metadata_csv)
    if not metadata:
        print("No valid metadata found. Exiting.")
        return

    clip_files = []
    for fname in os.listdir(args.clips_folder):
        if not fname.lower().endswith(('.mp4', '.mov')):
            continue
        clip_num = extract_clip_number(fname)
        if clip_num is None:
            print(f"Skipping {fname}: Couldn't extract clip number")
            continue
        clip_files.append((clip_num, fname))

    clip_files.sort(key=lambda x: x[0])

    for clip_num, fname in clip_files:
        if clip_num not in metadata:
            print(f"Skipping {fname}: No metadata for clip {clip_num}")
            continue

        clip_meta = metadata[clip_num]
        caption = generate_instagram_caption(clip_num, args.base_caption, clip_meta)
        filepath = os.path.join(args.clips_folder, fname)
        video_url = args.public_url.rstrip('/') + '/' + fname

        print(f"\n{'='*50}")
        print(f"Processing Clip {clip_num}: {clip_meta['headline']}")
        print(f"Video URL: {video_url}")

        container_id = create_instagram_container(args.ig_user_id, args.access_token, video_url, caption)
        if not container_id:
            print("Failed to create container, skipping...")
            continue

        media_id = publish_instagram_container(args.ig_user_id, args.access_token, container_id)
        if media_id:
            print(f"Upload successful! Media ID: {media_id}")
            with open('upload_log.json', 'a') as log_file:
                json.dump({
                    'timestamp': datetime.now().isoformat(),
                    'clip_number': clip_num,
                    'filename': fname,
                    'media_id': media_id,
                    'caption': caption
                }, log_file)
                log_file.write('\n')
        else:
            print("Failed to publish container")


if __name__ == '__main__':
    main()
