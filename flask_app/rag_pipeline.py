import os
import json
import re
import subprocess
import time
import pandas as pd
import numpy as np
import google.generativeai as genai
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import FAISS
from langchain_google_genai import GoogleGenerativeAIEmbeddings, ChatGoogleGenerativeAI
from langchain.prompts import PromptTemplate
from langchain.schema.runnable import RunnablePassthrough, RunnableLambda
from langchain.schema.output_parser import StrOutputParser
from langchain_core.documents import Document

# --- Configuration ---
BASE_PATH = "/app_data"
TRANSCRIPTS_PATH = os.path.join(BASE_PATH, "transcripts")
FAISS_INDEX_PATH = os.path.join(BASE_PATH, "faiss_index")
EMBEDDING_MODEL = 'models/text-embedding-004'

class DummyEmbeddings: pass

def sanitize_filename(title):
    title = title.replace(" ", "_")
    return re.sub(r'[^\w\s-]', '', title)

def fetch_transcripts_with_yt_dlp(video_data, output_dir):
    print("--- [Step 1] Starting Transcript Fetching ---")
    if not os.path.exists(output_dir): os.makedirs(output_dir)
    for video in video_data:
        title, url = video.get("title", "untitled"), video.get("link")
        if not url:
            print(f"Skipping '{title}' due to missing 'link'")
            continue
        safe_title = sanitize_filename(title)
        final_txt_path = os.path.join(output_dir, f"{safe_title}.txt")
        meta_path = os.path.join(output_dir, f"{safe_title}.meta.json")
        if os.path.exists(final_txt_path):
            print(f"Transcript for '{title}' already exists. Skipping.")
            continue
        print(f"Processing: {title}")
        vtt_template = os.path.join(output_dir, f"{safe_title}.%(ext)s")
        command = ['yt-dlp', '--write-auto-sub', '--sub-lang', 'en', '--sub-format', 'vtt', '--skip-download', '-o', vtt_template, url]
        try:
            subprocess.run(command, check=True, capture_output=True, text=True)
            vtt_filename = os.path.join(output_dir, f"{safe_title}.en.vtt")
            if os.path.exists(vtt_filename):
                with open(vtt_filename, 'r', encoding='utf-8') as f_vtt:
                    lines = [line.strip() for line in f_vtt.readlines() if '-->' not in line and 'WEBVTT' not in line and line.strip() and not line.strip().isdigit()]
                unique_lines = [line for i, line in enumerate(lines) if i == 0 or lines[i-1] != line]
                full_transcript = " ".join(unique_lines)
                with open(final_txt_path, 'w', encoding='utf-8') as f_txt: f_txt.write(full_transcript)
                with open(meta_path, 'w', encoding='utf-8') as f_meta: json.dump({"original_title": title, "link": url}, f_meta)
                os.remove(vtt_filename)
                print(f"SUCCESS: Saved transcript and metadata for '{title}'.")
        except subprocess.CalledProcessError as e: print(f"FAILURE: Could not fetch transcript for '{title}'. Error: {e.stderr}")
        except Exception as e: print(f"An unexpected error occurred for '{title}': {e}")
    print("--- Transcript Fetching Complete ---\n")

def clean_transcript_text(text):
    pattern = r'<[^>]+>'
    cleaned_text = re.sub(pattern, '', text)
    return re.sub(r'\s+', ' ', cleaned_text).strip()

def load_and_chunk_single_document(file_path, meta_path):
    base_name = os.path.basename(file_path)[:-4]
    doc_metadata = {"source": base_name}
    if os.path.exists(meta_path):
        with open(meta_path, 'r', encoding='utf-8') as f_meta:
            meta = json.load(f_meta)
            doc_metadata = {"source": meta.get("original_title", base_name), "link": meta.get("link")}
    
    with open(file_path, 'r', encoding='utf-8') as f:
        page_content = clean_transcript_text(f.read())
    
    text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
    split_texts = text_splitter.split_text(page_content)
    
    documents = []
    for i, text in enumerate(split_texts):
        chunk_metadata = doc_metadata.copy()
        chunk_metadata["unique_id"] = f"{base_name}::{i}"
        documents.append(Document(page_content=text, metadata=chunk_metadata))
        
    print(f"Split document '{base_name}' into {len(documents)} chunks")
    return documents

def configure_gemini(api_key):
    try:
        genai.configure(api_key=api_key)
        return True
    except Exception as e:
        print(f"Error configuring Gemini: {e}")
        return False

def process_new_videos(video_list, api_key):
    if not configure_gemini(api_key):
        return "Failed to configure Gemini API Key"
    fetch_transcripts_with_yt_dlp(video_list, TRANSCRIPTS_PATH)
    embeddings = GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL, google_api_key=api_key)
    if os.path.exists(FAISS_INDEX_PATH):
        print("Loading existing FAISS index...")
        vectorstore = FAISS.load_local(FAISS_INDEX_PATH, embeddings, allow_dangerous_deserialization=True)
    else:
        print("No FAISS index found. A new one will be created")
        vectorstore = None
    for video in video_list:
        safe_title = sanitize_filename(video['title'])
        txt_path = os.path.join(TRANSCRIPTS_PATH, f"{safe_title}.txt")
        meta_path = os.path.join(TRANSCRIPTS_PATH, f"{safe_title}.meta.json")
        if not os.path.exists(txt_path):
            continue
        new_documents = load_and_chunk_single_document(txt_path, meta_path)
        texts = [doc.page_content for doc in new_documents]
        ids = [doc.metadata['unique_id'] for doc in new_documents]
        if vectorstore is None:
            vectorstore = FAISS.from_texts(texts=texts, embedding=embeddings, ids=ids, metadatas=[doc.metadata for doc in new_documents])
        else:
            vectorstore.add_texts(texts=texts, ids=ids, metadatas=[doc.metadata for doc in new_documents])
        print(f"Added {len(new_documents)} chunks for '{video['title']}' to the index")
    if vectorstore:
        vectorstore.save_local(FAISS_INDEX_PATH)
        print("Successfully saved updated FAISS index")
        return f"Successfully processed {len(video_list)} videos and updated the index"
    return "Processing failed. No new data was added"

def _format_docs_with_sources(docs: list[Document]):
    formatted_content = "\n\n".join(doc.page_content for doc in docs)
    source_link_pairs = set()
    for doc in docs:
        source = doc.metadata.get("source", "Unknown Source")
        link = doc.metadata.get("link")
        if link: source_link_pairs.add((source, link))
    sorted_sources = sorted(list(source_link_pairs))
    formatted_sources = "\n".join(f"- [{source}]({link})" for source, link in sorted_sources)
    return f"COURSE CONTENT:\n{formatted_content}\n\nRELEVANT LECTURES:\n{formatted_sources}"

def get_rag_chain(api_key):
    if not os.path.exists(FAISS_INDEX_PATH): return None
    if not configure_gemini(api_key): raise Exception("Failed to configure Gemini API key.")
    embeddings = GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL, google_api_key=api_key)
    llm = ChatGoogleGenerativeAI(model="gemini-1.5-flash", temperature=0.5, google_api_key=api_key)
    vectorstore = FAISS.load_local(FAISS_INDEX_PATH, embeddings, allow_dangerous_deserialization=True)
    retriever = vectorstore.as_retriever(search_kwargs={"k": 5})
    template = """
    You are a helpful and friendly teaching assistant. Your personality is encouraging and supportive.
    Your role is to answer student questions based ONLY on the 'COURSE CONTENT' provided.
    
    Instructions:
    1.  Analyze the user's 'QUESTION'.
    2.  Formulate your answer by synthesizing information exclusively from the 'COURSE CONTENT'.
    3.  Frame your answers naturally, as if you are explaining a concept from the course. Start with phrases like "In the course, the instructor explains that..." or "According to the course materials...".
    4.  DO NOT use phrases like "Based on the provided text" or "Based on the context".
    5.  After your explanation, add a "Source(s):" section and list the 'RELEVANT LECTURES' that were provided in the context. This gives credit to the instructor's material.
    6.  If the 'COURSE CONTENT' does not contain the answer, you MUST state: "I'm sorry, but that topic doesn't seem to be covered in the instructor's materials." In this case, do not list any sources.

    CONTEXT:
    {context}
    
    ---
    
    QUESTION:
    {question}

    ANSWER:
    """
    prompt = PromptTemplate.from_template(template)
    rag_chain = ({"context": retriever | RunnableLambda(_format_docs_with_sources), "question": RunnablePassthrough()} | prompt | llm | StrOutputParser())
    return rag_chain