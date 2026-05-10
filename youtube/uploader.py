import os
import re
import sys
from dotenv import load_dotenv
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google import genai

load_dotenv()

# --- Constants ---
CLIENT_SECRETS_FILE = os.getenv("CLIENT_SECRETS_FILE", "client_secrets.json")
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
API_SERVICE_NAME = "youtube"
API_VERSION = "v3"
SUPPORTED_VIDEO_FORMATS = ('.mp4', '.mov', '.mkv', '.avi')

# --- Configuration ---
GEMINI_API_KEY = os.getenv("GOOGLE_API_KEY")


def get_authenticated_service():
    """Authenticates with the YouTube API and returns a service object."""
    flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRETS_FILE, SCOPES)
    credentials = flow.run_local_server()
    return build(API_SERVICE_NAME, API_VERSION, credentials=credentials)


def generate_metadata_with_ai(gemini_client, filename: str):
    """
    Generates AI-powered title, description, and tags from a video filename using Gemini.
    """
    prompt = f"""
    Create YouTube video metadata based on this filename: "{filename}"
    
    Requirements:
    1. Generate a compelling, clickable YouTube title (max 60 characters for best visibility)
    2. Write an engaging description (2-3 sentences) that encourages viewers to watch
    3. Create 10-15 relevant tags/keywords for YouTube SEO
    4. Make content appropriate for YouTube's community guidelines
    
    Format your response EXACTLY like this:
    TITLE: [Your generated title here]
    DESCRIPTION: [Your generated description here]
    TAGS: [#tag1, #tag2, #tag3, #tag4, #tag5, etc.]
    
    Example for filename "Attack.on.Titan.S03E16.Perfect.Game.mp4":

    Erwin Smith's final charge is one of the most heartbreaking and epic moments in anime history! 😭🐎 Witness the brutal sacrifice made for the future of humanity.

    #AttackOnTitan #AOT #ShingekiNoKyojin #SNK #ErwinSmith #LeviAckerman #BeastTitan #PerfectGame #Anime #AnimeEdit #AnimeReels #EpicAnime #SaddestAnimeMoments #AttackOnTitanSeason3
    """
    
    try:
        # Generate content using Gemini
        response = gemini_client.models.generate_content(
            model='gemini-2.0-flash',  # Use the latest model
            contents=prompt
        )
        
        ai_response = response.text.strip()
        
        # Parse the AI response
        title = ""
        description = ""
        tags = ""
        
        for line in ai_response.split('\n'):
            if line.startswith('TITLE:'):
                title = line.replace('TITLE:', '').strip()
            elif line.startswith('DESCRIPTION:'):
                description = line.replace('DESCRIPTION:', '').strip()
            elif line.startswith('TAGS:'):
                tags = line.replace('TAGS:', '').strip()
        
        # Validate and sanitize title
        if title:
            # Ensure title is not too long and contains valid characters
            title = ''.join(char for char in title if char.isprintable())
            title = title[:100].strip()  # YouTube's limit is 100 characters
        
        # Fallback if parsing failed
        if not title or not description or not tags:
            print("⚠️ AI response parsing failed, using fallback method...")
            return generate_metadata_from_filename_fallback(filename)
        
        print(f"🤖 AI Generated Metadata:")
        print(f"   Title: {title}")
        print(f"   Description: {description[:50]}...")
        print(f"   Tags: {tags}")
        
        return title, description, tags
        
    except Exception as e:
        print(f"⚠️ AI metadata generation failed: {e}")
        print("🔄 Using fallback method...")
        return generate_metadata_from_filename_fallback(filename)


def generate_metadata_from_filename_fallback(filename: str):
    """
    Fallback method: Generates basic metadata from filename when AI fails.
    """
    # Clean the filename to create a base for metadata
    clean_name = os.path.splitext(filename)[0]
    clean_name = re.sub(r'[._-]+', ' ', clean_name)
    clean_name = re.sub(r'\s+', ' ', clean_name).strip()

    # Sanitize and truncate the title
    sanitized_title = ''.join(char for char in clean_name if char.isprintable())
    truncated_title = sanitized_title[:100].strip()
    title = truncated_title if truncated_title else "Untitled Video"

    # Generate a simple description
    description = f"Watch this amazing video: {title}. Don't forget to like and subscribe for more content!"

    # Generate basic tags
    words = re.findall(r'\b\w+\b', clean_name.lower())
    tags_list = [word for word in words if len(word) > 2 and word.isalnum()]
    tags_list.extend(["video", "entertainment", "content"])
    tags = ', '.join(tags_list[:15])

    return title, description, tags


def initialize_upload(youtube, file_path, title, description, tags, category_id, privacy_status):
    """
    Initializes and performs the video upload to YouTube.
    """
    # Convert tags string to list if it's a string
    if isinstance(tags, str):
        tags_list = [tag.strip() for tag in tags.split(',')]
    else:
        tags_list = tags

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags_list,
            "categoryId": category_id
        },
        "status": {
            "privacyStatus": privacy_status
        }
    }

    media = MediaFileUpload(file_path, chunksize=-1, resumable=True)

    print(f"Uploading '{os.path.basename(file_path)}'...")
    request = youtube.videos().insert(
        part=','.join(body.keys()),
        body=body,
        media_body=media
    )

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"Uploaded {int(status.progress() * 100)}%")
    
    print(f"Upload Complete! Video ID: {response['id']}")
    print(f"Watch here: https://youtu.be/{response['id']}\n")
    return response


def main():
    """Main function to orchestrate the upload process."""
    # --- CONFIGURATION ---
    VIDEO_FOLDER_PATH = os.getenv("VIDEO_FOLDER_PATH", ".")
    CATEGORY_ID = "22"  # Default: 22 - People & Blogs
    PRIVACY_STATUS = "public"  # Can be "public", "private", or "unlisted"

    # Validate the folder path
    if not os.path.isdir(VIDEO_FOLDER_PATH):
        print(f"Error: The folder '{VIDEO_FOLDER_PATH}' does not exist.")
        print("Please update the VIDEO_FOLDER_PATH variable in the script.")
        sys.exit(1)

    # Initialize Gemini AI client
    gemini_client = None
    if GEMINI_API_KEY and GEMINI_API_KEY != "YOUR_GEMINI_API_KEY":
        try:
            gemini_client = genai.Client(api_key=GEMINI_API_KEY)
            print("✅ Gemini AI client initialized successfully!")
        except Exception as e:
            print(f"⚠️ Gemini AI initialization failed: {e}")
            print("🔄 Will use fallback metadata generation...")
    else:
        print("⚠️ Gemini API key not provided. Using fallback metadata generation...")

    # Authenticate with YouTube
    try:
        youtube = get_authenticated_service()
        print("✅ YouTube API authenticated successfully!")
    except Exception as e:
        print(f"Error during YouTube authentication: {e}")
        sys.exit(1)
        
    # Find all video files in the specified folder
    video_files = [f for f in os.listdir(VIDEO_FOLDER_PATH) if f.lower().endswith(SUPPORTED_VIDEO_FORMATS)]

    if not video_files:
        print(f"No video files found in '{VIDEO_FOLDER_PATH}'.")
        return

    print(f"Found {len(video_files)} video(s) to upload from '{VIDEO_FOLDER_PATH}'.")
    
    # Sort files alphabetically for consistent upload order
    video_files.sort()

    # Process and upload each video file
    for filename in video_files:
        file_path = os.path.join(VIDEO_FOLDER_PATH, filename)
        
        print("-" * 60)
        print(f"📹 Preparing: {filename}")
        print("-" * 60)
        
        # Generate metadata using AI or fallback method
        if gemini_client:
            title, description, tags = generate_metadata_with_ai(gemini_client, filename)
        else:
            title, description, tags = generate_metadata_from_filename_fallback(filename)

        try:
            initialize_upload(
                youtube,
                file_path,
                title,
                description,
                tags,
                CATEGORY_ID,
                PRIVACY_STATUS
            )
        except Exception as e:
            print(f"\n❌ An error occurred while uploading '{filename}': {e}")
            continue  # Move to the next file if an error occurs


if __name__ == '__main__':
    main()
