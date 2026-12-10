# Real Estate CRAG System (MVVM Architecture)

## Project Overview
This repository contains the Final Year Project (FYP) implementation of a **Corrective Retrieval-Augmented Generation (CRAG)** application, specifically tailored for real estate use-cases. The system operates on an MVVM (Model-View-ViewModel) architecture and offers role-based access to a real estate knowledge base through an AI-powered conversational interface.

Users interact with the system to ask complex queries about properties, tenancy laws, and real estate data. The system utilizes Large Language Models (LLMs) alongside vector-based document retrieval to produce highly accurate, grounded answers, backed by evidence. It enables users to query internal documents (e.g., tenancy agreements, policies) and receive **accurate, evidence-based answers**, while ensuring **data privacy and access control**.

Unlike traditional chatbots, this system:

* Uses **internal documents only (no external data leakage)**
* Applies **Corrective RAG (CRAG)** to reduce hallucinations
* Enforces **Role-Based Access Control (RBAC)** at both route and document levels

---

## 🎯 Objectives

* Improve retrieval of information from unstructured real estate documents
* Reduce hallucinated or unsupported answers from LLMs
* Answer any question about Kuala Lumpur (property, tenancy, neighbourhoods, transport, amenities) — strictly from the uploaded documents
* Ensure **secure and controlled access** to sensitive data
* Provide a **local, enterprise-ready AI assistant**

---

## 🧠 System Architecture

### 🔹 Tech Stack

| Component  | Technology         |
| ---------- | ------------------ |
| Frontend   | Angular 19         |
| Backend    | FastAPI            |
| Database   | SQLite             |
| Vector DB  | Qdrant             |
| LLM        | Phi-3 (via Ollama) |
| Embeddings | BGE-small          |
| Reranker   | BGE-reranker       |
| Auth       | JWT + Casbin RBAC  |

Our technology stack is partitioned into discrete layers to enhance modularity and maintainability:
- **Frontend (View)**: an `Angular 19` single-page app (standalone components, signals) in `frontend-angular/`, with token-by-token streaming, cited evidence and admin dashboards. The original Streamlit UI is kept in `frontend/` for reference but is no longer deployed.
- **Backend (API & Logic)**: Built with `FastAPI`, handling business logic, authentication, and orchestrating the AI pipeline.
- **Vector Database**: `Qdrant` is used to index and semantically search through real estate documents.
- **AI/LLM Engine**: `Ollama` running `phi3` locally for secure, on-premise inference. Chart extraction also runs on the local model by default; an external OpenAI backend can be enabled explicitly with `ENABLE_EXTERNAL_CHARTS=true`.
- **Relational Database**: SQLite handles structured relational data such as user accounts, Role-Based Access Control (RBAC), and persistent chat history.

## Key Features
- **AI-Powered Chat Interface**: Converse with an AI that sources strictly from uploaded administrative documents.
- **Role-Based Access Control (RBAC)**: Secure access gating mapping users to `Master`, `Admin`, and `Staff` roles.
- **Document Manager**: Upload and manage knowledge base documents with automatic chunking and vector embedding.
- **Data Visualizations**: Autonomously extracts parameters from complex queries and renders analytical charts.
- **System Metrics & Logging**: Comprehensive dashboard to evaluate AI accuracy (BLEU/ROUGE), token usage, and latency.

---

## 🔄 System Workflow

1. **User Authentication**

   * Login with username/password (bcrypt hashed)
   * Token-based authentication

2. **Authorization**

   * Route-level access via **Casbin RBAC**
   * Document-level filtering per user

3. **Query Processing (CRAG)**

   * Query classification
   * Context-aware rewriting (for follow-up questions)
   * Retrieval from Qdrant
   * Reranking for relevance
   * Answerability check (CRAG logic)

4. **Response Generation**

   * Generated using **Phi-3**
   * Strictly grounded on retrieved documents
   * Fallback if insufficient evidence

5. **Persistence**

   * Chat sessions stored in SQLite
   * Evidence, confidence, and metadata saved

---

## 🛠 Prerequisites

Ensure the following environments are installed and operational on your machine prior to execution:
1. **Docker Desktop**: Required to host the Qdrant vector database container.
2. **Ollama**: Must be running locally serving the baseline AI models. 
   - Ensure the required model is pulled: `ollama pull phi3:mini`
3. **Python 3.10+**: Base interpreter for backend and frontend.

---

## 🚀 Setup & Execution Guide

### 1. Database Initialization
From the root directory, launch the Qdrant container:
```powershell
docker compose up -d
```

### 2. Backend Setup
The FastAPI server manages the logical models and connections.
```powershell
# Navigate to backend directory
cd backend

# Initialize and activate the virtual environment
py -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install required dependencies
pip install -r requirements.txt
```

**Environment Variables**: copy `backend/.env.example` to `backend/.env`. Everything is optional for local development; the most relevant settings are:
```env
APP_ENV=development              # "production" enforces non-default passwords and explicit CORS origins
MASTER_PASSWORD=change-me        # first-start password for the master account
ADMIN_PASSWORD=change-me         # first-start password for the admin account
OLLAMA_BASE_URL=http://localhost:11434
LLM_MODEL=phi3:3.8b-instruct     # or my-real-estate-bot built from the Modelfile
# Optional: send answer text to OpenAI for chart extraction (off by default)
ENABLE_EXTERNAL_CHARTS=false
OPENAI_API_KEY=
```
With Docker Compose, put the same variables in a `.env` file next to `docker-compose.yml`; the backend reaches Ollama and Qdrant by service name automatically.

**Run the Backend Server**:
```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
> *Note: Initializing the server for the first time will automatically run database migrations and provision the default administrative accounts.*

### 3. Frontend Setup
Requires Node.js 20+. Run in a separate terminal:
```powershell
cd frontend-angular
npm install
npm start
```
> Opens on `http://localhost:4200` and proxies `/api` to the backend on port 8000.

---

## 🔐 Administrative Credentials

The application seeds two high-privileged accounts on first start, using `MASTER_PASSWORD` and `ADMIN_PASSWORD`.
In development, if those are unset, it falls back to `master` / `master123` and `admin` / `admin123` and prints a warning.
With `APP_ENV=production` the backend refuses to start until both are set to non-default values.

The Admin Docs page no longer has a separate password: access is controlled by the user's role (admin/master), enforced by the backend.

## 🔐 Security Features

* 🔒 Password hashing (bcrypt), timing-safe login
* 🔑 Token-based authentication with server-side logout and expired-token cleanup
* 🚫 Login lockout after repeated failures (per username)
* 🧾 Role-Based Access Control (Casbin) on every API route
* 📂 Document-level access restriction, also enforced for single-document scope and chat sessions
* 🧯 HTML escaping of document excerpts and generated summaries in the UI
* 📊 Audit logging & RBAC metrics

---

## 📂 Key Features

### 👤 User Features

* Secure login & session management
* Chat with document-based AI assistant
* Persistent chat history
* View supporting evidence (file, page and clause) & confidence
* Rate answers 👍 / 👎 (shown on the metrics dashboard)
* Export a conversation with its sources as Markdown
* Regenerate the last answer
* Pin, rename, delete chat sessions

### 🛠 Admin Features

* User management (create, update roles, delete)
* Document upload & access assignment
* System logs & monitoring dashboard
* RBAC analytics

---

## 📄 Document Processing Pipeline

* Upload document (PDF, DOCX, TXT, images; max 50 MB)
* Page-by-page text extraction (pypdf), with Docling OCR / layout parsing for scanned files
* Clause-aware chunking: chunks are split at clause and heading boundaries and keep their page number and clause id
* Embedding generation
* Storage in **Qdrant vector database**

### Retrieval
* Dense search in Qdrant, restricted to the documents the user may read
* Hybrid fusion: BM25 over the candidate pool, merged with the dense ranking (RRF), so exact clause numbers, RM amounts and names are not missed
* Cross-encoder reranking (BGE-reranker)
* Corrective step: if the first retrieval is judged not answerable, the query is rewritten once into contract wording and retrieved again before refusing
* Thresholds are configurable through environment variables (see `backend/.env.example`)

---

## 🧪 Evaluation Results

| Metric        | Result                    |
| ------------- | ------------------------- |
| Accuracy      | 86.67%                    |
| Precision     | 100%                      |
| Hallucination | 0% (within evaluated set) |

### 📊 Observations

* Strong performance on structured queries
* Failures mainly due to:

  * OCR limitations
  * Complex document layout
  * Entity proximity confusion

---

## ⚠️ Limitations

* OCR accuracy affects retrieval quality
* Complex layouts (tables, forms) may reduce precision
* Latency from retrieval + reranking pipeline
* Limited handling of highly ambiguous queries

---

## 🚀 Future Improvements

* Support for structured data (tables, forms) beyond Docling's Markdown export
* Calibrate retrieval thresholds against the evaluation dataset
* Faithfulness metric (NLI / RAGAS-style) to replace the lexical grounding score
* Split `crag_service.py` into classifier, rewriter, retriever and answerability modules
* Suggested follow-up questions

## 🧪 Running the tests

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest -q
```
The suite mocks the LLM, embeddings, reranker and Qdrant, so it runs without models or a GPU. It also runs on every push via GitHub Actions.

---

### 4. Access Application

* Frontend: http://localhost:4200 (dev server) or http://localhost (docker compose)
* Backend API: http://localhost:8000 (docs at `/docs`)

---

## 🌐 Scope

The assistant answers questions about **Kuala Lumpur**: property and tenancy matters, buying costs,
neighbourhoods, transport, schools, amenities and local services. Answers come **only from the uploaded
documents** — if no document covers a question, it says so rather than using the model's own knowledge.
Questions about places outside Kuala Lumpur (e.g. Penang, Johor) are declined before any search runs.
To cover a new topic, upload a document about it.

---

## 🚀 Live showcase on Hugging Face Spaces

`deploy/huggingface/` packages everything — Ollama with `phi3`, embedded Qdrant, the FastAPI backend and
the Angular app — into **one Docker container** that runs on a free Hugging Face *CPU basic* Space
(2 vCPU, 16 GB RAM). On every start it loads the sample KL documents from `backend/demo_data/`
and creates a public demo staff account, shown on the login page.

1. **Create the Space**: on huggingface.co → *New Space* → SDK **Docker** → *Blank* → hardware **CPU basic (free)**.
2. **Add secrets** (Space → Settings → *Variables and secrets*): `MASTER_PASSWORD` and `ADMIN_PASSWORD`.
   The backend refuses to start in production without them. Optionally `DEMO_PASSWORD` (default `kl-demo-2026`).
3. **Create a token**: huggingface.co → Settings → *Access Tokens* → **Write**.
4. **Publish** — either:
   - **GitHub Actions** (nothing to install): in this GitHub repo add the secret `HF_TOKEN` and the variable
     `HF_SPACE` (e.g. `your-name/kl-assistant`), then *Actions → deploy to Hugging Face Space → Run workflow*; or
   - **from your machine** (Git Bash on Windows): `HF_TOKEN=hf_xxx ./deploy/huggingface/push_to_space.sh your-name/kl-assistant`
5. The first build takes about 15–25 minutes (it bakes the models into the image). Then open
   `https://your-name-kl-assistant.hf.space`.

**What to expect on free hardware:** answers take roughly 20–60 seconds on CPU; the Space sleeps after a period
without visitors and takes a few minutes to wake; data resets on restart. Open it a few minutes before the
interview and ask one question to warm it up. For faster answers, switch the Space to a paid CPU/GPU tier,
or build with a smaller model: `LLM_MODEL` is a Docker build argument (e.g. `qwen2.5:3b-instruct`).

---

## 📁 Project Structure

```bash
backend/
  app/
    api/        # FastAPI routes
    services/   # CRAG, vector store logic
    db/         # database repositories
    core/       # security & dependencies

frontend-angular/
  src/app/core      # API client (SSE streaming), auth, guards
  src/app/features  # chat, documents, users, metrics, logs
frontend/           # legacy Streamlit UI (not deployed)
deploy/huggingface/ # single-container showcase (Dockerfile, start.sh, push script)
backend/demo_data/  # sample KL documents loaded in demo mode

nginx/
scripts/
docker-compose.yml
README.md
```

---

## 🧠 Key Contribution

This project demonstrates that a **secure, locally deployed CRAG system** can:

* Provide **accurate and grounded answers**
* Maintain **data privacy**
* Support **enterprise-level access control**

---

## ⭐ Acknowledgements

* Ollama (local LLM deployment)
* Qdrant (vector database)
* HuggingFace (embedding & reranking models)
* Casbin (RBAC framework)
