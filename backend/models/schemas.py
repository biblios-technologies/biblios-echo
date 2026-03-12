from pydantic import BaseModel, EmailStr
from typing import Optional

class YouTubeUploadRequest(BaseModel):
    youtube_url: str
    title: Optional[str] = None
    speaker: Optional[str] = None
    date: Optional[str] = None
