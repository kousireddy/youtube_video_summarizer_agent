import os
from dotenv import load_dotenv
from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_groq import ChatGroq
from backend.utils import format_duration

load_dotenv()

# Global variables for caching vector stores in memory per session (video_id)
# In production, you might want to expire these, but for a local desktop agent,
# a simple in-memory dict is perfect.
_vector_stores = {}
_embeddings_model = None

# Default Groq Model
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

def get_embeddings_model():
    """
    Lazy load the HuggingFace embeddings model.
    """
    global _embeddings_model
    if _embeddings_model is None:
        # Load a lightweight local embedding model
        # all-MiniLM-L6-v2 is fast, accurate, and consumes very little memory.
        _embeddings_model = HuggingFaceEmbeddings(
            model_name="sentence-transformers/all-MiniLM-L6-v2"
        )
    return _embeddings_model

def prepare_documents_from_transcript(transcript_entries: list) -> list:
    """
    Converts raw transcript entries into chunked Document objects.
    Groups entries to target roughly 150 words per chunk, keeping track of timestamps.
    """
    documents = []
    current_chunk_text = []
    current_chunk_start = None
    word_count = 0
    
    for entry in transcript_entries:
        start = entry['start']
        text = entry['text']
        
        if current_chunk_start is None:
            current_chunk_start = start
            
        current_chunk_text.append(text)
        word_count += len(text.split())
        
        # Once chunk exceeds ~150 words, compile and create a Document
        if word_count >= 150:
            content = " ".join(current_chunk_text)
            timestamp_str = format_duration(current_chunk_start)
            documents.append(Document(
                page_content=f"[{timestamp_str}] {content}",
                metadata={
                    "start_time": current_chunk_start,
                    "timestamp": timestamp_str
                }
            ))
            current_chunk_text = []
            current_chunk_start = None
            word_count = 0
            
    # Add any trailing text
    if current_chunk_text:
        content = " ".join(current_chunk_text)
        timestamp_str = format_duration(current_chunk_start if current_chunk_start is not None else 0.0)
        documents.append(Document(
            page_content=f"[{timestamp_str}] {content}",
            metadata={
                "start_time": current_chunk_start if current_chunk_start is not None else 0.0,
                "timestamp": timestamp_str
            }
        ))
        
    return documents

def initialize_vector_store(video_id: str, transcript_entries: list) -> bool:
    """
    Creates and caches a FAISS vector store in memory for the given video.
    """
    try:
        documents = prepare_documents_from_transcript(transcript_entries)
        if not documents:
            return False
            
        embeddings = get_embeddings_model()
        vector_store = FAISS.from_documents(documents, embeddings)
        _vector_stores[video_id] = vector_store
        return True
    except Exception as e:
        print(f"Error initializing vector store for video {video_id}: {e}")
        return False

def answer_video_question(video_id: str, question: str, api_key: str = None) -> dict:
    """
    Retrieves context for the question and generates an answer using Groq.
    Returns: {"answer": str, "sources": list}
    """
    groq_api_key = api_key or os.getenv("GROQ_API_KEY")
    if not groq_api_key:
        return {"answer": "Error: GROQ_API_KEY is not set. Please set it in your environment or configuration.", "sources": []}
        
    vector_store = _vector_stores.get(video_id)
    if not vector_store:
        return {
            "answer": "Error: Vector store for this video has not been initialized. Please load the video summary first.",
            "sources": []
        }
        
    # Retrieve relevant documents
    # k=4 retrieves the 4 most relevant chunks
    retriever = vector_store.as_retriever(search_kwargs={"k": 4})
    retrieved_docs = retriever.invoke(question)
    
    # Format context and compile source list
    context_parts = []
    sources = []
    for doc in retrieved_docs:
        context_parts.append(doc.page_content)
        timestamp = doc.metadata.get("timestamp", "00:00")
        start_time = doc.metadata.get("start_time", 0.0)
        # Avoid duplicate source entries
        if timestamp not in [s["timestamp"] for s in sources]:
            sources.append({
                "timestamp": timestamp,
                "start_time": start_time
            })
            
    context_text = "\n\n".join(context_parts)
    
    # Initialize the LLM
    llm = ChatGroq(
        temperature=0.2,
        groq_api_key=groq_api_key,
        model_name=GROQ_MODEL
    )
    
    # Prompt template for answering questions based on video context
    prompt = ChatPromptTemplate.from_messages([
        ("system", (
            "You are a helpful Q&A assistant designed to answer questions about a YouTube video "
            "based ONLY on the retrieved transcript snippets provided in the Context.\n\n"
            "Here is the Context from the video transcript:\n"
            "---------------------\n"
            "{context}\n"
            "---------------------\n\n"
            "Instructions:\n"
            "- Answer the user's question accurately and thoroughly based ONLY on the context provided above.\n"
            "- CRITICAL: Answer the user's question in the SAME language as the question itself. For example, "
            "if the user asks in Hindi, reply in Hindi; if they ask in Spanish, reply in Spanish; if they ask in English, reply in English.\n"
            "- If the context does not contain enough information to answer the question, state that you "
            "cannot find the answer in the video, but try to provide any relevant details if possible.\n"
            "- Incorporate timestamps (e.g. `[02:15]`) in your answer when referencing specific parts of "
            "the video if they are available in the context snippets. This helps the user locate the section.\n"
            "- Keep your tone professional, friendly, and helpful."
        )),
        ("user", "Question: {question}")
    ])
    
    # Create the LCEL chain
    chain = prompt | llm | StrOutputParser()
    
    # Run chain
    answer = chain.invoke({
        "context": context_text,
        "question": question
    })
    
    # Sort sources by start time so they display chronologically
    sources = sorted(sources, key=lambda x: x["start_time"])
    
    return {
        "answer": answer,
        "sources": sources
    }
