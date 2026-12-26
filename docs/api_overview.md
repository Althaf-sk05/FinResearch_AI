# FinResearch AI — API Overview

Base URL (default): `http://127.0.0.1:8000/api/v1`

Interactive OpenAPI / Swagger documentation is automatically served at `http://127.0.0.1:8000/docs` when the backend is running.

---

## Endpoints Summary

### Health & System
| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Verifies SQLite/PostgreSQL connectivity and checks Ollama & Gemini readiness. |
| `GET` | `/providers/status` | Detailed availability and configured model names for Ollama and Gemini. |
| `GET` | `/settings` | Returns persisted non-secret AI and RAG settings (never exposes API keys). |
| `PATCH` | `/settings` | Updates active LLM provider, model names, `chunk_size`, `chunk_overlap`, or `rag_top_k`. |
| `GET` | `/dashboard/summary` | Returns live database counts, status breakdown, and recent activity. |

### Annual Reports & Document Intelligence
| Method | Path | Description |
|---|---|---|
| `POST` | `/documents/upload` | Validates and ingests `.pdf`, `.docx`, or `.txt`, extracts text/tables with page numbers, chunks, embeds, and indexes into ChromaDB. |
| `GET` | `/documents` | Lists all uploaded documents with processing statuses and errors. |
| `GET` | `/documents/{document_id}` | Returns document metadata, summary, and page-numbered chunks. |
| `POST` | `/documents/{document_id}/summarize` | Generates and saves an AI summary from stored document chunks. |
| `POST` | `/documents/search` | Semantic vector search across indexed documents with page citations. |
| `DELETE` | `/documents/{document_id}` | Safely deletes vectors (ChromaDB), disk file, and database records. |

### Financial Statement Analysis & Company Comparison
| Method | Path | Description |
|---|---|---|
| `GET` | `/financials/companies` | Lists tracked companies and available reporting periods. |
| `GET` | `/financials/extract-from-document/{document_id}` | Scans an uploaded document for candidate financial figures to review before saving. |
| `POST` | `/financials/analyze` | Validates inputs, computes deterministic ratios (`revenue_growth`, `net_profit_margin`, `current_ratio`, `debt_to_equity`, `return_on_assets`), and persists reported vs. calculated metrics. |
| `GET` | `/financials/companies/{company_id}` | Retrieves saved metrics and ratios for a company (`?period_label=`). |
| `POST` | `/comparisons` | Compares 2–6 companies, flags period/unit mismatches and missing metrics, and optionally adds LLM commentary. |

### AI Research Chat (RAG)
| Method | Path | Description |
|---|---|---|
| `POST` | `/chat/sessions` | Creates a new persistent research conversation. |
| `GET` | `/chat/sessions` | Lists saved research sessions. |
| `GET` | `/chat/sessions/{session_id}` | Returns session details and full message history with citations. |
| `DELETE` | `/chat/sessions/{session_id}` | Deletes a session and its messages. |
| `POST` | `/chat/ask` | Runs the prompt-injection-hardened RAG pipeline and returns a cited answer (or honest abstention). |

### Financial News & Risk Analysis
| Method | Path | Description |
|---|---|---|
| `POST` | `/news/fetch` | Fetches articles from permitted public RSS feeds and validates URLs and publication dates. |
| `GET` | `/news` | Searches and filters saved news by keyword, company, or date range. |
| `POST` | `/news/{article_id}/summarize` | Summarizes only the verified headline and RSS snippet. |
| `POST` | `/risks/analyze` | Derives evidence-backed risks from metrics, documents, news, and optional LLM synthesis. |
| `GET` | `/risks` | Lists saved risk assessments (`?company_id=`). |

### Research Report Generation
| Method | Path | Description |
|---|---|---|
| `POST` | `/reports/generate` | Generates a 10-section report from verified DB records and exports `.md`, `.docx`, and `.pdf`. |
| `GET` | `/reports` | Lists generated research reports. |
| `GET` | `/reports/{report_id}` | Retrieves full 10-section report content. |
| `GET` | `/reports/{report_id}/export/{format}` | Downloads `md`, `docx`, or `pdf` report files. |
