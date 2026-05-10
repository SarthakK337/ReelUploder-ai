import os
import time
import random
import json
import subprocess
from google import genai
from instagrapi import Client
from instagrapi.exceptions import ClientError, LoginRequired

# --- Configuration ---
from dotenv import load_dotenv
load_dotenv()

USERNAME = os.getenv("INSTAGRAM_USERNAME")
PASSWORD = os.getenv("INSTAGRAM_PASSWORD")
GEMINI_API_KEY = os.getenv("GOOGLE_API_KEY")

# Set the path to the folder containing your video reels
FOLDER_PATH = os.getenv("REELS_FOLDER_PATH", ".")

# --- Constants ---
SESSION_FILE = "instagram_session.json"
MAX_VIDEO_DURATION = 107  # Maximum duration in seconds for a reel

def save_session(client):
    """Saves the current Instagram session to a file."""
    settings = client.get_settings()
    with open(SESSION_FILE, 'w') as file:
        json.dump(settings, file, indent=4)
    print("✅ Session saved!")

def load_session():
    """Loads an existing Instagram session if available."""
    if not os.path.exists(SESSION_FILE):
        return None
    
    client = Client()
    try:
        settings = client.load_settings(SESSION_FILE)
        client.set_settings(settings)
        client.login(USERNAME, PASSWORD)
        # Check if the session is still valid
        if client.get_timeline_feed():
            print("✅ Session loaded successfully!")
            return client
    except Exception as e:
        print(f"⚠️ Could not load session: {e}. A new login is required.")
        return None

def login_to_instagram():
    """Logs into Instagram, using a saved session if possible."""
    client = load_session()
    if client:
        return client
    
    print("No valid session found, attempting a new login...")
    client = Client()
    try:
        client.login(USERNAME, PASSWORD)
        print("✅ Successfully logged in!")
        save_session(client)
        return client
    except Exception as e:
        print(f"❌ Login failed: {e}")
        return None

def get_video_files(folder_path):
    """Returns a list of all video files in the specified folder."""
    video_extensions = ('.mp4', '.mov', '.avi', '.mkv')
    return [f for f in os.listdir(folder_path) 
            if f.lower().endswith(video_extensions) and 
            os.path.isfile(os.path.join(folder_path, f))]

def get_video_duration(video_path):
    """Gets the duration of a video file using ffprobe."""
    try:
        result = subprocess.run(
            ['ffprobe', '-v', 'error', '-show_entries', 
             'format=duration', '-of', 'default=noprint_wrappers=1:nokey=1', video_path],
            capture_output=True, text=True, check=True
        )
        return float(result.stdout)
    except FileNotFoundError:
        print("❌ ffprobe not found. Please install ffmpeg and ensure it's in your system's PATH.")
        return 0
    except Exception as e:
        print(f"⚠️ Error getting duration for {video_path}: {e}")
        return 0

def generate_caption(gemini_client, filename):
    """Generates an Instagram caption and hashtags using Gemini based on the filename."""
    prompt = f"""
    Create an engaging Instagram Reel caption and relevant hashtags for this reel.
    The context is from the video's filename: "{filename}"

    Requirements:
    1.  Write a catchy 1-2 sentence hook based on the filename. The hook should be exciting and make people want to watch.
    2.  Include 3-5 relevant emojis that match the tone.
    3.  Add 15-20 popular and relevant hashtags, Also, add hashtags specific to characters or events hinted at in the filename.
    4.  The entire response should be just the caption and hashtags, ready to be copy-pasted.

    Example for filename "Attack.on.Titan.S03E16.Perfect.Game.mp4":

    Erwin Smith's final charge is one of the most heartbreaking and epic moments in anime history! 😭🐎 Witness the brutal sacrifice made for the future of humanity.

    #AttackOnTitan #AOT #ShingekiNoKyojin #SNK #ErwinSmith #LeviAckerman #BeastTitan #PerfectGame #Anime #AnimeEdit #AnimeReels #EpicAnime #SaddestAnimeMoments #AttackOnTitanSeason3
    """
    
    try:
        # Use the client to generate content, specifying the model and contents
        response = gemini_client.models.generate_content(
            model='gemini-2.5-flash',  # Or 'gemini-pro'
            contents=prompt
        )
        caption = response.text.strip()
        
        # Fallback to ensure hashtags are present
        if '#' not in caption:
            caption += "\n\n#GeneratedCaption #Video #Reels"
            
        return caption
        
    except Exception as e:
        print(f"⚠️ Caption generation failed: {e}")
        # Fallback caption
        return f"Check out this epic moment!\n\nBased on: {filename}\n\n#Video #Reels #EpicMoment"

def upload_reels(client, gemini_client, folder_path, video_files):
    """Iterates through videos, generates captions, and uploads them."""
    for video_file in video_files:
        video_path = os.path.join(folder_path, video_file)
        print(f"\n{'='*50}\n▶️ Processing: {video_file}\n{'='*50}")
        
        # Check video duration
        duration = get_video_duration(video_path)
        if duration > MAX_VIDEO_DURATION:
            print(f"⏭️ Skipping {video_file}: Duration ({duration:.0f}s) exceeds the {MAX_VIDEO_DURATION}s limit.")
            continue
        if duration <= 0:
            print(f"⏭️ Skipping {video_file}: Could not determine a valid duration.")
            continue
            
        # Generate AI caption
        print("🤖 Generating AI caption...")
        caption = generate_caption(gemini_client, video_file)
        print(f"📝 Caption:\n{caption}")
            
        try:
            # Upload the reel
            print("⬆️ Starting upload...")
            client.clip_upload(
                path=video_path,
                caption=caption
            )
            print(f"✅ Successfully uploaded: {video_file}")
            
        except (ClientError, LoginRequired) as e:
            print(f"❌ Upload failed for {video_file}: {e}")
            print("A re-login might be required. Please check your session.")
            break  # Stop the process if login fails
        except Exception as e:
            print(f"❌ An unexpected error occurred with {video_file}: {e}")
        
        # Random wait between uploads to avoid spam detection
        wait_time = random.randint(37, 102)  # 7-17 minutes
        print(f"⏳ Waiting for {wait_time // 60} minutes and {wait_time % 60} seconds before next upload...")
        time.sleep(wait_time)

def main():
    """Main function to run the Instagram Reel uploader bot."""
    # --- Initialize Instagram Client ---
    client = login_to_instagram()
    if not client:
        print("❌ Could not authenticate with Instagram. Exiting.")
        return

    # --- Initialize Gemini Client ---
    if not GEMINI_API_KEY or GEMINI_API_KEY == "YOUR_GEMINI_API_KEY":
        raise ValueError("GEMINI_API_KEY is not set. Please add your key to the configuration.")
    gemini_client = genai.Client(api_key=GEMINI_API_KEY)
    print("✅ Gemini client initialized successfully!")
    
    # --- Check Folder Path ---
    if not os.path.exists(FOLDER_PATH):
        print(f"❌ Folder path does not exist: {FOLDER_PATH}")
        return
    
    # --- Get Video Files ---
    video_files = get_video_files(FOLDER_PATH)
    if not video_files:
        print("❌ No video files found in the specified folder.")
        return
    
    print(f"📹 Found {len(video_files)} videos to process.")
    
    # --- Start Upload Process ---
    upload_reels(client, gemini_client, FOLDER_PATH, video_files)
    
    print("\n✅ All videos have been processed.")

if __name__ == "__main__":
    main()
