# TubeChat Python Backend

Python service responsible for transcript extraction + YouTube metadata.

## Setup

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Run

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

## Endpoints

- `GET /health`
- `POST /transcript`

Request body:

```json
{ "video_id": "dQw4w9WgXcQ" }
```
