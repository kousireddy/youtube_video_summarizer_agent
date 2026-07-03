import os
import uvicorn
from fastapi import FastAPI, HTTPException, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional

from backend.utils import (
    extract_youtube_video_id,
    get_video_metadata,
    get_youtube_transcript,
    format_duration,
    download_youtube_audio,
    transcribe_audio_with_groq
)
from backend.summarizer import generate_summary
from backend.rag import initialize_vector_store, answer_video_question

app = FastAPI(
    title="YouTube Video Summarizer Agent API",
    description="Backend API for summarizing YouTube videos and asking questions using RAG.",
    version="1.0.0"
)

# Enable CORS (useful if run in dual-server dev mode, e.g., Live Server)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic Schemas
class SummarizeRequest(BaseModel):
    url: str
    api_key: Optional[str] = None

class AskRequest(BaseModel):
    video_id: str
    question: str
    api_key: Optional[str] = None

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"detail": f"Server Error: {str(exc)}"}
    )

@app.post("/api/summarize")
async def api_summarize(req: SummarizeRequest):
    # 1. Extract Video ID
    video_id = extract_youtube_video_id(req.url)
    if not video_id:
        raise HTTPException(status_code=400, detail="Invalid YouTube URL. Please verify the URL format.")
        
    # 2. Get API Key
    api_key = req.api_key or os.getenv("GROQ_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=400,
            detail="Groq API key is missing. Please set the GROQ_API_KEY environment variable or provide it in the UI."
        )
        
    try:
        # 3. Fetch Transcript (with fallback to Groq Whisper audio transcription)
        transcript_entries = []
        try:
            transcript_entries = get_youtube_transcript(video_id)
        except Exception as transcript_err:
            print(f"Standard transcript retrieval failed: {transcript_err}. Falling back to Groq Whisper...")
            audio_path = None
            try:
                audio_path = download_youtube_audio(video_id)
                transcript_entries = transcribe_audio_with_groq(audio_path, api_key)
            except Exception as fallback_err:
                raise HTTPException(
                    status_code=500,
                    detail=f"Could not retrieve YouTube captions, and Whisper audio transcription failed: {str(fallback_err)}"
                )
            finally:
                # Always clean up the downloaded audio file
                if audio_path and os.path.exists(audio_path):
                    try:
                        os.remove(audio_path)
                    except Exception as cleanup_err:
                        print(f"Failed to delete temp audio file {audio_path}: {cleanup_err}")
        
        if not transcript_entries:
            raise HTTPException(status_code=400, detail="No transcript content could be generated for this video.")
            
        # 4. Fetch Metadata
        metadata = get_video_metadata(video_id)
        
        # 5. Calculate video duration based on transcript
        last_entry = transcript_entries[-1]
        total_seconds = last_entry['start'] + last_entry['duration']
        duration_str = format_duration(total_seconds)
            
        metadata["duration"] = duration_str
        
        # 6. Generate Summary
        summary = generate_summary(transcript_entries, api_key=api_key)
        
        # 7. Initialize Vector Store for RAG Q&A
        vector_store_initialized = initialize_vector_store(video_id, transcript_entries)
        
        return {
            "success": True,
            "video_id": video_id,
            "metadata": metadata,
            "summary": summary,
            "rag_enabled": vector_store_initialized
        }
        
    except HTTPException as http_exc:
        raise http_exc
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to summarize video: {str(e)}")

@app.post("/api/ask")
async def api_ask(req: AskRequest):
    # 1. Get API Key
    api_key = req.api_key or os.getenv("GROQ_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=400,
            detail="Groq API key is missing. Please set the GROQ_API_KEY environment variable or provide it in the UI."
        )
        
    try:
        result = answer_video_question(req.video_id, req.question, api_key=api_key)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to process RAG question: {str(e)}")

# Mount static files to serve the frontend directly on localhost:PORT/
# Check if the frontend folder exists first
frontend_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")
if os.path.exists(frontend_dir):
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
else:
    print(f"Warning: Frontend directory not found at {frontend_dir}. Serving API only.")

if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    
    print(f"Starting server on http://{host}:{port}")
    uvicorn.run("backend.main:app", host=host, port=port, reload=True)
