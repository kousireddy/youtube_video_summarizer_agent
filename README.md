# 🎥 YouTube Video Summarizer with AI + RAG

An AI-powered application that summarizes YouTube videos and allows users to chat with the video using Retrieval-Augmented Generation (RAG).

Instead of watching an entire video, users can instantly get:

- 📝 AI-generated summary
- 🎯 Key takeaways
- ❓ Ask questions about the video
- 🔍 Semantic search over transcript
- ⚡ Fast responses using Groq LLM

---

# 🚀 Features

- Extract transcript from YouTube videos
- AI-generated concise summaries
- Chunk long transcripts automatically
- Generate embeddings using Sentence Transformers
- Store embeddings in ChromaDB / FAISS
- Retrieval-Augmented Generation (RAG)
- Ask questions about the video
- FastAPI backend
- Groq LLM integration
- REST APIs
- Modular project structure

---

# 🛠 Tech Stack

## Backend

- FastAPI
- Python

## LLM

- Groq
- LangChain

## Vector Database

- ChromaDB
- FAISS

## Embedding Model

- sentence-transformers

Example:

```
all-MiniLM-L6-v2
```

## Video Processing

- yt-dlp

## AI Framework

- LangChain
- LangGraph

---

# 📂 Project Structure

```
youtube-video-summarizer/
│
├── app/
│   ├── rag.py
│   ├── summarizer.py
│   ├── utils.py
│   └── main.py
│
│
├── requirements.txt
│
├── .env
│
└── README.md
```

---

# ⚙️ Installation

## Clone Repository

```bash
git clone https://github.com/yourusername/youtube-video-summarizer.git

cd youtube-video-summarizer
```

---

## Create Virtual Environment

Windows

```bash
python -m venv venv

venv\Scripts\activate
```

Linux / Mac

```bash
python3 -m venv venv

source venv/bin/activate
```

---

## Install Dependencies

```bash
pip install -r requirements.txt
```

---

# 🔑 Environment Variables

Create a `.env` file.

```env
GROQ_API_KEY=your_groq_api_key
```

---

# ▶️ Run Server

```bash
uvicorn backend.main:app --reload
```

Server runs on

```
http://127.0.0.1:8000
```

Swagger Documentation

```
http://127.0.0.1:8000/docs
```

---

# 🔄 Workflow

```
YouTube URL
      │
      ▼
Download Transcript
      │
      ▼
Text Cleaning
      │
      ▼
Chunking
      │
      ▼
Embedding Generation
      │
      ▼
Store in ChromaDB
      │
      ▼
Generate Summary
      │
      ▼
User Question
      │
      ▼
Similarity Search
      │
      ▼
Relevant Chunks
      │
      ▼
Groq LLM
      │
      ▼
Final Answer
```

---

# 📌 API Endpoints

## Generate Summary

```
POST /summarize
```

Request

```json
{
    "url": "https://youtube.com/watch?v=VIDEO_ID"
}
```

Response

```json
{
    "summary":"..."
}
```

---

## Ask Questions

```
POST /chat
```

Request

```json
{
    "question":"What are the main topics discussed?"
}
```

Response

```json
{
    "answer":"..."
}
```

---

# 🧠 RAG Pipeline

The project follows a Retrieval-Augmented Generation pipeline.

1. Fetch transcript
2. Clean transcript
3. Split into chunks
4. Generate embeddings
5. Store embeddings
6. Perform similarity search
7. Retrieve relevant chunks
8. Pass retrieved context to Groq
9. Generate accurate answer

---

# 📦 Major Dependencies

### AI

- langchain
- langchain-community
- langchain-core
- langchain-groq

### Embeddings

- sentence-transformers
- transformers

### Vector Database

- chromadb
- faiss-cpu

### API

- fastapi
- uvicorn

### Utilities

- yt-dlp
- python-dotenv
- requests

---

# 💡 Example Use Cases

- Summarize long YouTube lectures
- Learn from technical tutorials quickly
- Ask questions about educational videos
- Extract important concepts
- Interview preparation
- Revision before exams
- Research assistance

---

# 📸 Future Improvements

- Multi-language support
- PDF summary export
- Timestamped summaries
- Voice chat
- Multiple video comparison
- Playlist summarization
- User authentication
- History of summarized videos
- Streaming responses
- Docker deployment

---

# 📄 License

This project is licensed under the MIT License.

---

# ⭐ Support

If you found this project helpful, consider giving it a ⭐ on GitHub.

Happy Coding! 🚀