# FinResearch AI — System Architecture

> **Disclaimer:** FinResearch AI is built strictly for financial research and educational purposes. It does not provide personalized investment advice.

---

## 1. Architectural Principles

FinResearch AI follows a **5-layer modular architecture** designed to stay approachable for beginners while adhering to production engineering standards:

1. **Separation of Concerns**: UI rendering, HTTP routing, domain calculations, AI orchestration, and database persistence live in separate packages.
2. **Deterministic Math Over LLM Math**: All financial ratios (revenue growth, profit margins, current ratio, debt-to-equity, ROA) are computed in Python with explicit validation and zero-division guards—never left to an LLM to guess.
3. **Evidence-Grounded AI**: Answers, risk findings, and report narratives must cite retrieved document chunks (filename + page number) or verified RSS metadata (`source_name`, `publication_date`, `article_url`), or explicitly state when evidence is insufficient.
4. **Hybrid Local-First AI**: Local inference via **Ollama (`llama3.2:3b`)** and local embeddings (**`all-MiniLM-L6-v2`**) work without any cloud API keys; **Google Gemini** is supported as an optional cloud provider behind the same `BaseLLMProvider` interface.
5. **Database Portability**: Developed on **SQLite** via **SQLAlchemy 2.x** + **Alembic**, avoiding SQLite-only SQL so `DATABASE_URL` can switch to **PostgreSQL** later with minimal friction.

---

## 2. Five-Layer Design

```mermaid
flowchart TD
    UI["Presentation Layer<br/>Streamlit Dashboard (frontend/)"] -->|"HTTP/JSON (httpx)"| API["API Layer<br/>FastAPI Routers & Pydantic Schemas (backend/api/)"]
    API --> SVC["Business Logic Layer<br/>Documents, Financials, Compare, News, Risk, Reports (backend/services/)"]
    SVC --> AI["AI Layer<br/>LLM Providers, Embeddings, Chroma RAG, Prompts (ai_engine/)"]
    SVC --> DB["Data Layer<br/>SQLite / SQLAlchemy + File Storage (backend/models/, data/)"]
    AI --> VEC["Vector Storage<br/>ChromaDB (vectorstore/)"]
```

### Layer Responsibilities

| Layer | Folder | Responsibilities |
|---|---|---|
| **Presentation** | `frontend/` | 9-page Streamlit SaaS dashboard, Plotly charts, upload forms, chat UI, custom CSS, typed API client. |
| **API** | `backend/api/`, `backend/schemas/` | FastAPI endpoints (`/api/v1/...`), request/response validation, sanitized error responses. |
| **Business Logic** | `backend/services/` | Document parsing, ratio engine, multi-company comparison, RSS news collection, risk extraction, report generation (MD/DOCX/PDF). |
| **AI Engine** | `ai_engine/` | `BaseLLMProvider` (`OllamaProvider`, `GeminiProvider`), `SentenceTransformer` embeddings, ChromaDB retriever, prompt-injection-hardened RAG pipeline. |
| **Data & Storage** | `backend/db/`, `backend/models/`, `data/`, `vectorstore/` | SQLAlchemy ORM tables, Alembic migrations, UUID-isolated uploads, ChromaDB collections. |

---

## 3. Planned Database Schema (Phase 2)

- `companies`: Normalized company profiles (`id`, `name`, `ticker`, `sector`, `created_at`).
- `uploaded_documents`: Document metadata (`id`, `company_id`, `original_filename`, `stored_filename`, `file_type`, `file_size_bytes`, `reporting_year`, `page_count`, `status`, `error_message`, `created_at`).
- `document_chunks`: Tracked chunks linked to ChromaDB vector IDs (`id`, `document_id`, `chunk_index`, `page_number`, `chroma_id`, `token_estimate`).
- `financial_metrics`: Reported and calculated values tagged with `is_calculated`, `period_label`, `unit`, and `source_document_id`.
- `research_sessions` & `chat_messages`: Persistent Q&A sessions, user/assistant turns, and JSON source citations.
- `news_articles`: `title`, `source_name`, `article_url`, `publication_date`, `event_date_note`, `summary`, `topic_query`.
- `risk_assessments`: `category`, `severity`, `description`, `evidence_excerpt`, `uncertainty_note`, `source_type`, `source_ref`.
- `research_reports`: Generated report metadata, Markdown content, and export file paths.
- `application_settings`: Active LLM provider, model selection, and RAG tuning parameters (secrets remain in `.env`, never stored in plain UI responses).

---

## 4. Security & Reliability Boundaries

- **Upload Isolation**: Extension allowlist (`.pdf`, `.docx`, `.txt`), max size enforcement (`MAX_UPLOAD_SIZE_MB`), UUID-based storage filenames to prevent path traversal, and zero execution of uploaded files.
- **Prompt Injection Defense**: Retrieved chunks are wrapped in explicit data delimiters and accompanied by system instructions forbidding retrieved text from altering assistant rules.
- **Safe Error Handling**: Internal stack traces are logged server-side and replaced with structured HTTP error messages for clients.
- **Secret Hygiene**: API keys live exclusively in `.env` (git-ignored) and are never exposed in logs, responses, or frontend state.
