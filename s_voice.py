import os
import subprocess
import time
import json
from datetime import datetime
from pathlib import Path

# Configuration
S3_BUCKET_PATH = "s3://transcriber-voice/"
ENDPOINT_URL = "https://nyc3.digitaloceanspaces.com"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOCAL_VOICES_DIR = os.path.join(BASE_DIR, "voices")
SYNC_INTERVAL_HOURS = 1
SYNC_INTERVAL_SECONDS = SYNC_INTERVAL_HOURS * 3600  # Convert hours to seconds
TRACKING_FILE = os.path.join(BASE_DIR, "s3_sync_tracking.json")

# Supported audio file extensions (S3 bucket contains only voice/audio files)
AUDIO_EXTENSIONS = {'.mp3', '.wav', '.m4a', '.flac', '.ogg', '.aac', '.wma', '.mp4', '.m4v'}

# Create voices directory if it doesn't exist
os.makedirs(LOCAL_VOICES_DIR, exist_ok=True)

def load_tracking_data():
    """Load the tracking data from JSON file."""
    if os.path.exists(TRACKING_FILE):
        try:
            with open(TRACKING_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"Error loading tracking file: {e}")
            return {"downloaded_files": [], "sync_history": []}
    return {"downloaded_files": [], "sync_history": []}

def save_tracking_data(tracking_data):
    """Save the tracking data to JSON file."""
    try:
        with open(TRACKING_FILE, 'w', encoding='utf-8') as f:
            json.dump(tracking_data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"Error saving tracking file: {e}")

def is_audio_file(filename):
    """Check if file is an audio file based on extension."""
    ext = os.path.splitext(filename)[1].lower()
    return ext in AUDIO_EXTENSIONS

def get_local_files():
    """Get list of audio files currently in the local voices directory."""
    local_files = set()
    if os.path.exists(LOCAL_VOICES_DIR):
        for file in os.listdir(LOCAL_VOICES_DIR):
            file_path = os.path.join(LOCAL_VOICES_DIR, file)
            if os.path.isfile(file_path) and is_audio_file(file):
                local_files.add(file)
    return local_files

def sync_from_s3():
    """Sync files from S3 to local directory."""
    print(f"\n{'='*80}")
    print(f"[  S3 Sync  ] Starting sync at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*80}\n")
    
    # Load tracking data
    tracking_data = load_tracking_data()
    downloaded_files = set(tracking_data.get("downloaded_files", []))
    
    # Get files before sync
    files_before = get_local_files()
    
    try:
        # Run AWS S3 sync command with DigitalOcean Spaces endpoint
        print(f"[  S3 Sync  ] Running: aws s3 cp {S3_BUCKET_PATH} \"{LOCAL_VOICES_DIR}\" --recursive --endpoint-url {ENDPOINT_URL}")
        print(f"[  S3 Sync  ] Endpoint: {ENDPOINT_URL}")
        print(f"[  S3 Sync  ] This may take a while depending on file size and network speed...\n")
        
        result = subprocess.run(
            ["aws", "s3", "cp", S3_BUCKET_PATH, LOCAL_VOICES_DIR, "--recursive", "--endpoint-url", ENDPOINT_URL],
            capture_output=True,
            text=True,
            timeout=3600  # 1 hour timeout for the sync operation
        )
        
        # Get audio files after sync (filter for audio files only)
        files_after = get_local_files()
        
        # Find new audio files
        new_files = files_after - files_before
        
        # Update tracking data
        sync_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        sync_info = {
            "timestamp": sync_time,
            "files_before": len(files_before),
            "files_after": len(files_after),
            "new_files_count": len(new_files),
            "new_files": list(new_files),
            "success": result.returncode == 0
        }
        
        tracking_data["sync_history"].append(sync_info)
        tracking_data["downloaded_files"] = list(files_after)
        
        # Keep only last 100 sync records to prevent file from growing too large
        if len(tracking_data["sync_history"]) > 100:
            tracking_data["sync_history"] = tracking_data["sync_history"][-100:]
        
        # Save tracking data
        save_tracking_data(tracking_data)
        
        if result.returncode == 0:
            print(f"[  S3 Sync  ] Sync completed successfully!")
            print(f"[  S3 Sync  ] Audio files before: {len(files_before)}")
            print(f"[  S3 Sync  ] Audio files after: {len(files_after)}")
            print(f"[  S3 Sync  ] New audio files downloaded: {len(new_files)}")
            
            if new_files:
                print(f"\n[  New Audio Files  ]")
                for file in sorted(new_files):
                    print(f"  - {file}")
            else:
                print(f"[  S3 Sync  ] No new audio files found.")
            
            print(f"\n[  S3 Sync  ] Sync completed at {sync_time}")
        else:
            print(f"[  S3 Sync  ] Sync completed with errors:")
            print(f"[  Error  ] {result.stderr}")
            sync_info["error"] = result.stderr
            save_tracking_data(tracking_data)
        
        print(f"{'='*80}\n")
        
        return sync_info
        
    except subprocess.TimeoutExpired:
        error_msg = "Sync operation timed out after 1 hour"
        print(f"[  Error  ] {error_msg}")
        sync_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        sync_info = {
            "timestamp": sync_time,
            "success": False,
            "error": error_msg
        }
        tracking_data["sync_history"].append(sync_info)
        save_tracking_data(tracking_data)
        return sync_info
        
    except FileNotFoundError:
        error_msg = "AWS CLI not found. Please install AWS CLI and ensure it's in your PATH."
        print(f"[  Error  ] {error_msg}")
        return None
        
    except Exception as e:
        error_msg = f"Unexpected error during sync: {str(e)}"
        print(f"[  Error  ] {error_msg}")
        sync_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        sync_info = {
            "timestamp": sync_time,
            "success": False,
            "error": error_msg
        }
        tracking_data = load_tracking_data()
        tracking_data["sync_history"].append(sync_info)
        save_tracking_data(tracking_data)
        return sync_info

def format_time_remaining(seconds):
    """Format seconds into a readable time string."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    return f"{hours:02d}h {minutes:02d}m {secs:02d}s"

def main():
    """Main function to run continuous S3 sync."""
    print(f"{'='*80}")
    print(f"[  S3 Auto-Sync  ] Starting automatic S3 sync service")
    print(f"[  Configuration  ]")
    print(f"  S3 Path: {S3_BUCKET_PATH}")
    print(f"  Endpoint URL: {ENDPOINT_URL}")
    print(f"  Local Directory: {LOCAL_VOICES_DIR}")
    print(f"  Sync Interval: Every {SYNC_INTERVAL_HOURS} hour(s)")
    print(f"  Tracking File: {TRACKING_FILE}")
    print(f"  File Type: Voice/Audio files only")
    print(f"  Supported formats: {', '.join(sorted(AUDIO_EXTENSIONS))}")
    print(f"{'='*80}\n")
    
    # Load and display current tracking info
    tracking_data = load_tracking_data()
    if tracking_data.get("sync_history"):
        last_sync = tracking_data["sync_history"][-1]
        print(f"[  Last Sync  ] {last_sync.get('timestamp', 'Never')}")
        print(f"[  Tracked Audio Files  ] {len(tracking_data.get('downloaded_files', []))} files")
    print()
    
    # Perform initial sync
    print(f"[  Initial Sync  ] Performing initial sync...")
    sync_from_s3()
    
    # Continuous sync loop
    sync_count = 1
    print(f"[  Auto-Sync  ] Service is now running. Will sync every {SYNC_INTERVAL_HOURS} hour(s).")
    print(f"[  Auto-Sync  ] Press Ctrl+C to stop the service.\n")
    
    try:
        while True:
            # Wait for the sync interval
            wait_time = SYNC_INTERVAL_SECONDS
            print(f"[  Next Sync  ] Waiting {format_time_remaining(wait_time)} until next sync...")
            
            # Countdown with updates every minute
            while wait_time > 0:
                time.sleep(min(60, wait_time))  # Sleep in 1-minute increments
                wait_time -= 60
                if wait_time > 0:
                    print(f"[  Next Sync  ] {format_time_remaining(wait_time)} remaining...")
            
            # Perform sync
            sync_count += 1
            print(f"\n[  Sync #{sync_count}  ]")
            sync_from_s3()
            
    except KeyboardInterrupt:
        print(f"\n\n{'='*80}")
        print(f"[  Auto-Sync  ] Service stopped by user")
        print(f"[  Auto-Sync  ] Total syncs performed: {sync_count}")
        print(f"{'='*80}\n")
    except Exception as e:
        print(f"\n[  Error  ] Unexpected error in main loop: {str(e)}")
        print(f"[  Auto-Sync  ] Service stopped due to error\n")

if __name__ == "__main__":
    main()

