import os
from dotenv import load_dotenv
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_groq import ChatGroq
from backend.utils import format_duration
from typing import List

load_dotenv()

# Default Groq Model
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

def format_transcript_with_timestamps(transcript_entries: list) -> str:
    """
    Groups transcript entries into 30-second blocks with timestamps
    to make it readable and provide reference timestamps for the LLM.
    """
    if not transcript_entries:
        return "No transcript available."
        
    formatted_lines = []
    current_block_start = transcript_entries[0]['start']
    current_block_text = []
    
    for entry in transcript_entries:
        start = entry['start']
        text = entry['text']
        
        # Group entries in 30-second blocks
        if start - current_block_start >= 30.0:
            timestamp_str = format_duration(current_block_start)
            formatted_lines.append(f"[{timestamp_str}] {' '.join(current_block_text)}")
            current_block_start = start
            current_block_text = [text]
        else:
            current_block_text.append(text)
            
    # Add the last block
    if current_block_text:
        timestamp_str = format_duration(current_block_start)
        formatted_lines.append(f"[{timestamp_str}] {' '.join(current_block_text)}")
        
    return "\n".join(formatted_lines)


def _split_into_chunks(text: str, max_chars: int = 3000) -> List[str]:
    """
    Split text into chunks of approximately `max_chars` characters, breaking on newline boundaries
    so timestamp blocks stay intact.
    """
    if not text:
        return []

    lines = text.splitlines()
    chunks = []
    current = []
    cur_len = 0

    for line in lines:
        line_len = len(line) + 1
        if cur_len + line_len > max_chars and current:
            chunks.append("\n".join(current))
            current = [line]
            cur_len = line_len
        else:
            current.append(line)
            cur_len += line_len

    if current:
        chunks.append("\n".join(current))

    return chunks

def generate_summary(transcript_entries: list, api_key: str = None) -> str:
    """
    Orchestrates the summarization of the video transcript using Groq and LangChain.
    """
    groq_api_key = api_key or os.getenv("GROQ_API_KEY")
    if not groq_api_key:
        raise ValueError("GROQ_API_KEY is not set. Please provide it in your environment or configuration.")
        
    # Format the transcript with timestamps
    formatted_transcript = format_transcript_with_timestamps(transcript_entries)
    
    # If transcript is short, use a single-shot prompt for simplicity
    if len(formatted_transcript) < 2000:
        llm = ChatGroq(
            temperature=0.0,
            groq_api_key=groq_api_key,
            model_name=GROQ_MODEL
        )

        prompt = ChatPromptTemplate.from_messages([
            ("system", (
                "You are an expert content analyzer and summarizer. Your goal is to analyze the "
                "provided YouTube video transcript (which includes timestamps) and produce a "
                "high-quality, structured summary in Markdown.\n\n"
                "IMPORTANT: Only use information present in the transcript. Do NOT fabricate facts, dates, or names.\n\n"
                "Write the entire summary in the same language as the transcript. Include three sections: \n"
                "1) Overview: 3-4 concise sentences.\n"
                "2) Key Takeaways: 5-7 actionable bullet points.\n"
                "3) Chronological Breakdown: list key topics anchored to timestamps found in the transcript (e.g., `[02:15]`).\n\n"
                "Adhere strictly to Markdown and start directly with the content."
            )),
            ("user", "Here is the YouTube video transcript with timestamps:\n\n{transcript}")
        ])

        chain = prompt | llm | StrOutputParser()
        return chain.invoke({"transcript": formatted_transcript})

    # For longer transcripts, do a map-reduce style summarization to improve accuracy and reduce hallucinations.
    chunks = _split_into_chunks(formatted_transcript, max_chars=3000)

    llm_chunk = ChatGroq(
        temperature=0.0,
        groq_api_key=groq_api_key,
        model_name=GROQ_MODEL
    )

    chunk_prompt = ChatPromptTemplate.from_messages([
        ("system", (
            "You are an expert summarizer. Summarize the following chunk of a YouTube transcript.\n\n"
            "Rules: 1) Only use information present in the chunk. Do NOT invent or add external facts.\n"
            "2) Keep language identical to the transcript language. 3) Output MUST be Markdown with three short sections: \n"
            "- Overview: 1-2 short sentences.\n"
            "- Key Takeaways: 3-5 short bullet points.\n"
            "- Chronological Breakdown: list the main events/topics in this chunk with timestamps present in the chunk.\n\n"
            "Keep each section brief and factual."
        )),
        ("user", "Transcript chunk:\n\n{transcript}")
    ])

    chunk_chain = chunk_prompt | llm_chunk | StrOutputParser()

    chunk_summaries = []
    for c in chunks:
        try:
            s = chunk_chain.invoke({"transcript": c})
            chunk_summaries.append(s)
        except Exception:
            # If a chunk fails, fall back to a shorter summary directly from the chunk text
            chunk_summaries.append(f"(failed to summarize chunk)\n\n{c[:500]}")

    # Merge step: combine chunk summaries into one final polished summary
    llm_final = ChatGroq(
        temperature=0.15,
        groq_api_key=groq_api_key,
        model_name=GROQ_MODEL
    )

    merge_prompt = ChatPromptTemplate.from_messages([
        ("system", (
            "You are an expert editor and summarizer. Combine the following chunk-level summaries into one coherent, high-quality Markdown summary.\n\n"
            "Requirements: \n"
            "- Do NOT add information not present in the chunk summaries. If sources conflict, prefer conservative wording (e.g., 'the speaker suggests' or 'appears to').\n"
            "- Produce three sections in the same language as the chunks: Overview (3-4 sentences), Key Takeaways (5-7 bullets), Chronological Breakdown (use timestamps when available).\n"
            "- Clean up duplicate bullets, merge related points, and order the chronological breakdown by timestamp.\n\n"
            "Start directly with the Markdown output."
        )),
        ("user", "Here are the chunk summaries:\n\n{transcript}")
    ])

    merge_chain = merge_prompt | llm_final | StrOutputParser()
    merged_input = "\n\n---CHUNK_SUMMARY---\n\n".join(chunk_summaries)
    return merge_chain.invoke({"transcript": merged_input})
