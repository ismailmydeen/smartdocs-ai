# SmartDocs AI – Chat with Your PDFs

SmartDocs AI is a local AI-powered PDF question-answering application built using Retrieval-Augmented Generation (RAG).

Users can upload PDF documents and ask questions in natural language. The application retrieves relevant information from uploaded documents and generates context-aware answers using a locally running Large Language Model.

## Key Features

- Upload and process PDF documents.
- Extract text and split it into overlapping chunks.
- Generate semantic embeddings using Sentence Transformers.
- Store and retrieve document embeddings using ChromaDB.
- Ask questions based on uploaded PDF content.
- Generate answers using Ollama and Qwen 2.5.
- Display source document and chunk references.
- Reject questions when relevant document information is unavailable.
- Maintain conversation history using SQLite.
- Support session-based conversations and follow-up questions.
- List and delete uploaded documents.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, FastAPI |
| Frontend | HTML, CSS, JavaScript |
| Database | SQLite |
| Vector Database | ChromaDB |
| Embedding Model | all-MiniLM-L6-v2 |
| LLM | Qwen 2.5 3B |
| LLM Runtime | Ollama |
| PDF Processing | PyMuPDF |
| ORM | SQLAlchemy |

## Architecture

PDF Upload → Text Extraction → Text Chunking → Embedding Generation → ChromaDB → Semantic Retrieval → Ollama LLM → Answer with Sources

## Project Structure

```text
smartdocs-ai/
│
├── main.py
├── database.py
├── models.py
├── smartdocs_history.db
├── requirements.txt
├── .gitignore
│
├── chroma_db/
│
└── frontend/
    ├── index.html
    ├── style.css
    └── script.js
```

## Installation and Setup

### 1. Clone the repository

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
cd smartdocs-ai
```

### 2. Create a virtual environment

```bash
python -m venv venv
```

### 3. Activate the environment

Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Install and start Ollama

Install Ollama and download the model:

```bash
ollama pull qwen2.5:3b
```

Make sure Ollama is running locally.

### 6. Start the FastAPI backend

```bash
python -m uvicorn main:app --reload
```

Backend:

http://127.0.0.1:8000

API documentation:

http://127.0.0.1:8000/docs

### 7. Start the frontend

Open another terminal:

```bash
cd frontend
python -m http.server 5500
```

Open:

http://127.0.0.1:5500/

## How It Works

1. User uploads a PDF document.
2. PyMuPDF extracts the document text.
3. Text is divided into smaller overlapping chunks.
4. Sentence Transformers generates embeddings.
5. ChromaDB stores the embeddings.
6. User submits a question.
7. The application retrieves relevant document chunks.
8. Retrieved context is passed to the local Qwen model through Ollama.
9. The generated answer and source references are displayed.

## Project Objective

This project demonstrates practical implementation of Backend AI Engineering concepts, including REST APIs, document processing, vector databases, semantic search, RAG pipelines, local LLM integration, and database-backed conversation management.

## Developer

Built as a hands-on AI Engineering project to explore and implement end-to-end RAG applications using open-source technologies.

## Application Screenshot

![SmartDocs AI](screenshots/smartdocs-home.png)