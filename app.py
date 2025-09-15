# app.py
import os
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel
import yt_dlp
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

# Create downloads directory
os.makedirs('downloads', exist_ok=True)

app = FastAPI(title="Media Downloader API")

# Enable CORS so your frontend can call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Change to your frontend domain in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------- Request/Response Models ----------
class DownloadRequest(BaseModel):
    url: str
    format: str = "best"  # video format id or "mp3"

# ---------- Helper Functions ----------
def get_available_formats(url: str):
    ydl_opts = {'format': 'best', 'noplaylist': True, 'quiet': True, 'no_warnings': True}
    formats = []

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            format_dict = {}
            for f in info.get('formats', []):
                if f.get('vcodec') != 'none' and f.get('height'):
                    resolution = f"{f['height']}p"
                    if resolution not in format_dict or f.get('tbr', 0) > format_dict[resolution].get('tbr', 0):
                        format_dict[resolution] = {'format_id': f['format_id'], 'resolution': resolution, 'tbr': f.get('tbr', 0)}
            formats = list(format_dict.values())
            formats.sort(key=lambda x: int(x['resolution'][:-1]), reverse=True)
            formats = formats[:5]
    except Exception as e:
        print(f"Error extracting formats: {e}")
        formats = [{'format_id': 'best', 'resolution': 'Best Available'}]
    
    return formats

def download_media(url: str, format_id: str):
    """Download video or audio and return file path"""
    filename_template = "downloads/%(title)s.%(ext)s"
    
    ydl_opts = {}
    if format_id == "mp3":
        ydl_opts = {
            'format': 'bestaudio/best',
            'outtmpl': filename_template,
            'quiet': True,
            'no_warnings': True,
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
        }
    else:
        ydl_opts = {
            'format': format_id if format_id != 'best' else 'best[ext=mp4]/best',
            'outtmpl': filename_template,
            'quiet': True,
            'no_warnings': True,
        }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        file_path = ydl.prepare_filename(info)
        if format_id == "mp3":
            file_path = os.path.splitext(file_path)[0] + ".mp3"

        if not os.path.exists(file_path):
            # fallback: search in downloads
            title = info.get('title', 'file')
            for f in os.listdir("downloads"):
                if title.replace('/', '_').replace('\\', '_') in f:
                    file_path = os.path.join("downloads", f)
                    break

        if not os.path.exists(file_path):
            raise HTTPException(status_code=500, detail="Download failed")

    return file_path

# ---------- Routes ----------
@app.get("/")
def index():
    return {"message": "Welcome to Media Downloader API. Use /formats or /download endpoints."}

@app.get("/formats")
def formats(url: str = Query(..., description="Video URL")):
    formats = get_available_formats(url)
    return {"url": url, "formats": formats}

@app.post("/download")
def download(request: DownloadRequest):
    url = request.url
    format_id = request.format.lower()
    
    try:
        file_path = download_media(url, format_id)
        return FileResponse(file_path, filename=os.path.basename(file_path))
    except Exception as e:
        print(f"Error downloading media: {e}")
        raise HTTPException(status_code=500, detail=str(e))
