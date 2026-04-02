from __future__ import annotations

import re
from typing import List

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import (
    NoTranscriptFound,
    TranscriptsDisabled,
    VideoUnavailable,
)
from yt_dlp import YoutubeDL

app = FastAPI(title='TubeChat Transcript Backend', version='1.0.0')

ZERO_WIDTH_RE = re.compile(r"[\u200B-\u200D\uFEFF]")
WHITESPACE_RE = re.compile(r"\s+")


class TranscriptRequest(BaseModel):
    video_id: str


class Segment(BaseModel):
    text: str
    offset: int
    duration: int


class VideoMeta(BaseModel):
    title: str
    channelName: str
    durationSeconds: int
    thumbnailUrl: str | None


class TranscriptResponse(BaseModel):
    segments: List[Segment]
    meta: VideoMeta


def clean_text(text: str) -> str:
    text = ZERO_WIDTH_RE.sub('', text)
    text = WHITESPACE_RE.sub(' ', text)
    return text.strip()


def fetch_meta(video_id: str) -> VideoMeta:
    url = f'https://www.youtube.com/watch?v={video_id}'
    opts = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
        'extract_flat': False,
    }

    try:
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception:
        info = None

    if not info:
        return VideoMeta(
            title='',
            channelName='',
            durationSeconds=0,
            thumbnailUrl=f'https://i.ytimg.com/vi/{video_id}/hqdefault.jpg',
        )

    return VideoMeta(
        title=info.get('title') or '',
        channelName=info.get('uploader') or info.get('channel') or '',
        durationSeconds=int(info.get('duration') or 0),
        thumbnailUrl=info.get('thumbnail') or f'https://i.ytimg.com/vi/{video_id}/hqdefault.jpg',
    )


def fetch_segments(video_id: str) -> List[Segment]:
    try:
        transcript_list = YouTubeTranscriptApi().list(video_id)

        transcript = None
        pickers = [
            lambda t: t.find_manually_created_transcript(['en']),
            lambda t: t.find_generated_transcript(['en']),
            lambda t: t.find_transcript(['en']),
        ]

        for picker in pickers:
            try:
                transcript = picker(transcript_list)
                break
            except Exception:
                continue

        if transcript is None:
            transcript = transcript_list.find_transcript([tr.language_code for tr in transcript_list])

        rows = transcript.fetch()
    except VideoUnavailable:
        raise HTTPException(status_code=404, detail='Video not found or unavailable')
    except (NoTranscriptFound, TranscriptsDisabled):
        raise HTTPException(status_code=404, detail='Transcript not available')
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f'Transcript fetch failed: {exc}')

    segments: List[Segment] = []
    for row in rows:
        text = clean_text(row.text)
        if not text:
            continue
        start_sec = float(row.start)
        dur_sec = float(row.duration)

        segments.append(
            Segment(
                text=text,
                offset=round(start_sec * 1000),
                duration=round(dur_sec * 1000),
            )
        )

    if not segments:
        raise HTTPException(status_code=404, detail='Transcript is empty or could not be parsed')

    return segments


@app.get('/health')
def health() -> dict[str, str]:
    return {'status': 'ok'}


@app.post('/transcript', response_model=TranscriptResponse)
def transcript(req: TranscriptRequest) -> TranscriptResponse:
    video_id = req.video_id.strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id):
        raise HTTPException(status_code=400, detail='Invalid YouTube video ID')

    segments = fetch_segments(video_id)
    meta = fetch_meta(video_id)
    return TranscriptResponse(segments=segments, meta=meta)
