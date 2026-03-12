# youtube.py
import yt_dlp
from fastapi import HTTPException


def get_youtube_info(youtube_url: str) -> dict:
    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'extract_flat': False
    }
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(youtube_url, download=False)
            
            return {
                'title': info.get('title', 'Untitled'),
                'thumbnail_url': info.get('thumbnail'),
                'duration_seconds': info.get('duration'),
                'upload_date': info.get('upload_date'),
                'description': info.get('description', ''),
                'channel': info.get('channel', ''),
                'video_id': info.get('id')
            }
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to get YouTube info: {str(e)}"
        )
    
def download_youtube_audio(youtube_url: str, output_path: str) -> str:
    ydl_opts = {
        'format': 'bestaudio/best',
        'outtmpl': output_path,

        # retry / timeout protection
        'retries': 10,
        'fragment_retries': 10,
        'socket_timeout': 30,

        'quiet': True,
        'no_warnings': True,

        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }],
    }
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([youtube_url])
            return output_path + '.mp3'
    except Exception as e:
        raise Exception(f"Audio download failed: {str(e)}")