import requests
import chromadb
import fitz

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sentence_transformers import SentenceTransformer

from database import engine, SessionLocal
from models import Base, ConversationHistory


# --------------------------------------------------
# 1. Initialize SmartDocs AI
# --------------------------------------------------

Base.metadata.create_all(bind=engine)

app = FastAPI(title="SmartDocs AI")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


embedding_model = SentenceTransformer("all-MiniLM-L6-v2")

chroma_client = chromadb.PersistentClient(path="./chroma_db")

collection = chroma_client.get_or_create_collection(
    name="smartdocs_documents"
)


# --------------------------------------------------
# 2. Request Models
# --------------------------------------------------

class QuestionRequest(BaseModel):
    question: str
    session_id: str = "default"


class SearchRequest(BaseModel):
    question: str
    filename: str | None = None


# --------------------------------------------------
# 3. Text Chunking
# --------------------------------------------------

def split_text_into_chunks(text, chunk_size=500, overlap=100):
    chunks = []
    start = 0

    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end]

        if chunk.strip():
            chunks.append(chunk)

        start += chunk_size - overlap

    return chunks


# --------------------------------------------------
# 4. Query Rewriting
# --------------------------------------------------

def rewrite_question(question, conversation_context):
    if not conversation_context:
        return question

    prompt = f"""
You are a question rewriting assistant.

PREVIOUS CONVERSATION:
{conversation_context}

CURRENT QUESTION:
{question}

Your task is to rewrite the CURRENT QUESTION as a standalone
question only when it depends on the previous conversation.

Rules:
1. If the current question is clear and independent, return it unchanged.
2. Use previous conversation only to resolve references such as
   "it", "they", "them", "those", or "that".
3. Never replace a new topic with an older topic.
4. Do not answer the question.
5. Do not add facts that are not needed to clarify the question.
6. Return only the rewritten question, without explanation.

REWRITTEN QUESTION:
"""

    try:
        response = requests.post(
            "http://127.0.0.1:11434/api/generate",
            json={
                "model": "qwen2.5:3b",
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0
                }
            },
            timeout=120
        )

        response.raise_for_status()

        rewritten_question = response.json()["response"].strip()
        return rewritten_question or question

    except requests.exceptions.RequestException:
        return question


# --------------------------------------------------
# 5. Home Endpoint
# --------------------------------------------------

@app.get("/")
def home():
    return {
        "message": "Welcome to SmartDocs AI",
        "status": "Running",
        "developer": "Backend AI Engineer"
    }


# --------------------------------------------------
# 6. About Endpoint
# --------------------------------------------------

@app.get("/about")
def about():
    return {
        "project": "SmartDocs AI",
        "description": "AI-powered PDF question answering system",
        "technologies": [
            "Python",
            "FastAPI",
            "Sentence Transformers",
            "ChromaDB",
            "Ollama",
            "Qwen 2.5"
        ]
    }


# --------------------------------------------------
# 7. Upload PDF
# --------------------------------------------------

@app.post("/upload-pdf")
async def upload_pdf(file: UploadFile = File(...)):
    pdf_bytes = await file.read()

    if not pdf_bytes:
        raise HTTPException(
            status_code=400,
            detail="Uploaded PDF is empty"
        )

    try:
        document = fitz.open(
            stream=pdf_bytes,
            filetype="pdf"
        )
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Invalid PDF file"
        )

    total_pages = len(document)
    extracted_text = ""

    for page in document:
        extracted_text += page.get_text()

    document.close()

    if not extracted_text.strip():
        raise HTTPException(
            status_code=400,
            detail="No readable text found in PDF"
        )

    chunks = split_text_into_chunks(extracted_text)
    embeddings = embedding_model.encode(chunks)

    collection.upsert(
        ids=[
            f"{file.filename}_{i}"
            for i in range(len(chunks))
        ],
        documents=chunks,
        embeddings=embeddings.tolist(),
        metadatas=[
            {
                "filename": file.filename,
                "chunk_index": i,
                "total_pages": total_pages
            }
            for i in range(len(chunks))
        ]
    )

    return {
        "filename": file.filename,
        "total_pages": total_pages,
        "total_chunks": len(chunks),
        "total_embeddings": len(embeddings),
        "embedding_dimension": int(embeddings.shape[1]),
        "database_status": "Embeddings stored successfully in ChromaDB"
    }


# --------------------------------------------------
# 8. Semantic Search
# --------------------------------------------------

@app.post("/search")
def search_documents(request: SearchRequest):
    if collection.count() == 0:
        raise HTTPException(
            status_code=404,
            detail="No documents uploaded"
        )

    query_embedding = embedding_model.encode(
        [request.question]
    )

    where_filter = None

    if request.filename:
        where_filter = {
            "filename": request.filename
        }

    results = collection.query(
        query_embeddings=query_embedding.tolist(),
        n_results=2,
        where=where_filter
    )

    if not results["documents"] or not results["documents"][0]:
        raise HTTPException(
            status_code=404,
            detail="No matching documents found"
        )

    return {
        "question": request.question,
        "filename": request.filename,
        "results": results["documents"][0],
        "distances": results["distances"][0],
        "source_references": [
            {
                "filename": metadata["filename"],
                "chunk_index": metadata["chunk_index"]
            }
            for metadata in results["metadatas"][0]
        ]
    }


# --------------------------------------------------
# 9. Ask AI - RAG + Query Rewriting + Similarity Filter
# --------------------------------------------------

@app.post(
    "/ask",
    responses={
        404: {"description": "No relevant documents found"},
        500: {"description": "Failed to save conversation history"},
        502: {"description": "Error communicating with AI model"},
        503: {"description": "Ollama server unavailable"},
        504: {"description": "AI response timed out"}
    }
)
def ask_question(request: QuestionRequest):

    # Step 1: Check uploaded documents
    if collection.count() == 0:
        raise HTTPException(
            status_code=404,
            detail="No documents uploaded. Please upload a PDF first."
        )

    # Step 2: Retrieve previous conversations for this session
    db = SessionLocal()

    try:
        previous_conversations = (
            db.query(ConversationHistory)
            .filter(
                ConversationHistory.session_id == request.session_id
            )
            .order_by(ConversationHistory.id.desc())
            .limit(3)
            .all()
        )

        previous_conversations.reverse()

    finally:
        db.close()

    # Step 3: Prepare conversation context
    conversation_context = "\n\n".join(
        [
            f"Previous Question: {item.question}\n"
            f"Previous Answer: {item.answer}"
            for item in previous_conversations
        ]
    )

    # Step 4: Rewrite follow-up question
    rewritten_question = rewrite_question(
        request.question,
        conversation_context
    )

    # Step 5: Generate embedding
    query_embedding = embedding_model.encode(
        [rewritten_question]
    )

    # Step 6: Search relevant PDF chunks
    results = collection.query(
        query_embeddings=query_embedding.tolist(),
        n_results=3
    )

    # Step 7: Get retrieved documents and distances
    all_documents = results["documents"][0]
    all_metadatas = results["metadatas"][0]
    all_distances = results["distances"][0]

    # Step 8: Filter irrelevant chunks
    # This is an experimental threshold; evaluate it with your own PDFs.
    DISTANCE_THRESHOLD = 1.2

    filtered_results = [
        (doc, metadata, distance)
        for doc, metadata, distance in zip(
            all_documents,
            all_metadatas,
            all_distances
        )
        if distance < DISTANCE_THRESHOLD
    ]

    # Step 9: Check relevant results
    if not filtered_results:
        raise HTTPException(
            status_code=404,
            detail="No sufficiently relevant information found in uploaded documents."
        )

    documents = [
        item[0]
        for item in filtered_results
    ]

    metadatas = [
        item[1]
        for item in filtered_results
    ]

    distances = [
        item[2]
        for item in filtered_results
    ]

    # Step 10: Prepare document context and source references
    context = "\n\n".join(documents)

    source_references = [
        {
            "filename": metadata["filename"],
            "chunk_index": metadata["chunk_index"]
        }
        for metadata in metadatas
    ]

    # Step 11: Create improved RAG answer prompt
    prompt = f"""
You are SmartDocs AI, an intelligent document assistant.

Your task is to answer the user's question using the uploaded
document context provided below.

DOCUMENT CONTEXT:
{context}

PREVIOUS CONVERSATION:
{conversation_context}

CURRENT USER QUESTION:
{request.question}

STANDALONE QUESTION FOR RETRIEVAL:
{rewritten_question}

STRICT RULES:
1. Use ONLY the DOCUMENT CONTEXT as the factual source for your answer.
2. Do not invent facts or add unsupported information.
3. Use previous conversation ONLY to understand follow-up references.
   Previous answers are not a factual source.
4. If the answer is not available in the document context, say:
   "I couldn't find this information in the uploaded documents."
5. If the document gives only partial information, explain only
   what it supports and clearly mention the limitation.
6. Explain concepts in simple, beginner-friendly language.
7. Use bullet points or numbered steps when helpful.
8. Avoid repeating the same information.
9. If you provide code, ensure it is syntactically valid and logically
   consistent with the document context.
10. Do not claim that code was tested or executed unless it actually was.

IMPORTANT:
The document context is your only factual source.
Do not answer from general knowledge.

Write a clear and accurate answer.

ANSWER:
"""

    # Step 12: Send prompt to Ollama
    try:
        response = requests.post(
            "http://127.0.0.1:11434/api/generate",
            json={
                "model": "qwen2.5:3b",
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0
                }
            },
            timeout=120
        )

        response.raise_for_status()
        ai_answer = response.json()["response"].strip()

    except requests.exceptions.ConnectionError:
        raise HTTPException(
            status_code=503,
            detail="Ollama server is unavailable"
        )

    except requests.exceptions.Timeout:
        raise HTTPException(
            status_code=504,
            detail="AI response timed out"
        )

    except requests.exceptions.RequestException:
        raise HTTPException(
            status_code=502,
            detail="Error communicating with AI model"
        )

    # Step 13: Save conversation history
    db = SessionLocal()

    try:
        new_conversation = ConversationHistory(
            question=request.question,
            answer=ai_answer,
            session_id=request.session_id
        )

        db.add(new_conversation)
        db.commit()

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Failed to save conversation history"
        )

    finally:
        db.close()

    # Step 14: Return response
    return {
        "question": request.question,
        "rewritten_question": rewritten_question,
        "answer": ai_answer,
        "retrieved_chunks": documents,
        "source_references": source_references,
        "similarity_distances": distances
    }


# --------------------------------------------------
# 10. Get Conversation History
# --------------------------------------------------

@app.get("/history")
def get_conversation_history(session_id: str | None = None):
    db = SessionLocal()

    try:
        query = db.query(ConversationHistory)

        if session_id:
            query = query.filter(
                ConversationHistory.session_id == session_id
            )

        conversations = (
            query
            .order_by(ConversationHistory.id.desc())
            .all()
        )

        return {
            "total_conversations": len(conversations),
            "session_id": session_id,
            "history": [
                {
                    "id": item.id,
                    "session_id": item.session_id,
                    "question": item.question,
                    "answer": item.answer
                }
                for item in conversations
            ]
        }

    finally:
        db.close()


# --------------------------------------------------
# 11. Get Uploaded Documents
# --------------------------------------------------

@app.get("/documents")
def get_documents():
    results = collection.get(
        include=["metadatas"]
    )

    documents = {}

    for metadata in results["metadatas"]:
        filename = metadata["filename"]

        if filename not in documents:
            documents[filename] = {
                "total_chunks": 0,
                "total_pages": metadata.get("total_pages", 0)
            }

        documents[filename]["total_chunks"] += 1

    document_list = [
        {
            "filename": filename,
            "total_pages": details["total_pages"],
            "total_chunks": details["total_chunks"]
        }
        for filename, details in documents.items()
    ]

    return {
        "total_documents": len(document_list),
        "documents": document_list
    }


# --------------------------------------------------
# 12. Delete Uploaded Document
# --------------------------------------------------

@app.delete("/documents/{filename}")
def delete_document(filename: str):
    results = collection.get(
        where={
            "filename": filename
        },
        include=["metadatas"]
    )

    if not results["ids"]:
        raise HTTPException(
            status_code=404,
            detail="Document not found"
        )

    collection.delete(
        ids=results["ids"]
    )

    return {
        "message": "Document deleted successfully",
        "filename": filename,
        "deleted_chunks": len(results["ids"])
    }


# --------------------------------------------------
# 13. Delete Conversation
# --------------------------------------------------

@app.delete("/history/{conversation_id}")
def delete_conversation(conversation_id: int):
    db = SessionLocal()

    try:
        conversation = (
            db.query(ConversationHistory)
            .filter(
                ConversationHistory.id == conversation_id
            )
            .first()
        )

        if conversation is None:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found"
            )

        db.delete(conversation)
        db.commit()

        return {
            "message": "Conversation deleted successfully",
            "conversation_id": conversation_id
        }

    finally:
        db.close()
