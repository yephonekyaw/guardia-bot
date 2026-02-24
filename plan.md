# Guardia Bot — Implementation Plan

## Context

Guardia Bot is a Telegram chatbot for the Kaggle MedGemma hackathon. It accepts uploaded medical PDFs (radiology reports, lab results, discharge summaries, prescriptions, clinical notes, chronic disease reports), processes them through an agentic pipeline powered by MedGemma on Vertex AI, and returns patient-friendly plain-language explanations. Per-user health records persist across conversations via SQLite + ChromaDB.

**Confirmed stack:**
- Telegram: `python-telegram-bot` (polling, local)
- AI: MedGemma (`medgemma-4b-it`) via Google Vertex AI endpoint
- Agents: Google ADK (`google-adk`) with `SequentialAgent`
- Vector store: ChromaDB (embedded, persistent)
- Structured storage: SQLite
- PDF: `pymupdf` (digital) + `pytesseract` (OCR fallback for scanned)
- Embeddings: `text-embedding-004` via Vertex AI


## Project Structure

```
guardia-bot/
├── main.py                      # Entry point: starts Telegram polling
├── pyproject.toml               # Dependencies
├── .env                         # TELEGRAM_TOKEN, GCP_PROJECT, GCP_REGION, MEDGEMMA_ENDPOINT_ID
├── guardia/
│   ├── config.py                # pydantic-settings Settings class
│   ├── schemas/
│   │   └── health.py            # DocumentType enum, LabResult, Medication, HealthRecord
│   ├── db/
│   │   ├── sqlite.py            # Table creation + CRUD (users, documents, health_records)
│   │   └── vector_store.py      # ChromaDB: per-user collections, embed + query
│   ├── document/
│   │   ├── extractor.py         # PDF → text (pymupdf + pytesseract OCR fallback)
│   │   └── chunker.py           # Overlapping character-based chunking
│   ├── agents/
│   │   ├── tools.py             # ADK FunctionTools: vector_search, sqlite_get_records
│   │   ├── schema_extraction.py # LlmAgent: classify doc + extract HealthRecord JSON
│   │   ├── context_retrieval.py # LlmAgent: retrieve relevant chunks + SQLite records
│   │   ├── caregiver.py         # LlmAgent: MedGemma-powered patient-friendly reasoning
│   │   ├── composer.py          # LlmAgent: format final Telegram message + disclaimer
│   │   └── pipeline.py          # SequentialAgent wiring all four agents
│   ├── prompts/
│   │   ├── schema_extraction.py # System prompt + user template for extraction
│   │   └── caregiver.py         # System prompt + templates for caregiver + summary
│   └── telegram/
│       ├── bot.py               # Application builder + handler registration
│       └── handlers.py          # /start, /help, /records, document upload, text query
└── data/                        # Runtime data, git-ignored
    ├── guardia.db
    └── chroma/
```


## Dependencies (`pyproject.toml`)

```toml
dependencies = [
    "python-telegram-bot>=22.0",
    "google-adk>=1.0.0",
    "google-cloud-aiplatform>=1.60.0",
    "pymupdf>=1.24.0",
    "pytesseract>=0.3.13",
    "Pillow>=10.0.0",
    "chromadb>=0.5.0",
    "pydantic>=2.7.0",
    "pydantic-settings>=2.3.0",
    "python-dotenv>=1.0.0",
    "aiofiles>=23.0.0",
]
```

OS-level: `brew install tesseract` for OCR.


## Pydantic Schemas (`guardia/schemas/health.py`)

```python
class DocumentType(str, Enum):
    RADIOLOGY_REPORT | LABORATORY_TEST | DISCHARGE_SUMMARY
    PRESCRIPTION | CLINICAL_VISIT_NOTE | CHRONIC_DISEASE_MONITORING | UNKNOWN

class LabResult(BaseModel):
    test_name, value, unit, reference_range, is_abnormal

class Medication(BaseModel):
    name, dosage, frequency, duration, route

class HealthRecord(BaseModel):
    document_type, document_date, patient_name, physician_name, facility_name
    primary_diagnosis, secondary_diagnoses[], clinical_findings
    lab_results[], medications[]
    follow_up_instructions, discharge_instructions, warning_signs[]
    imaging_modality, imaging_findings, radiology_impression   # radiology
    monitored_condition, metrics{}                              # chronic disease
    extraction_notes
```


## SQLite Schema (`guardia/db/sqlite.py`)

```sql
users          (id, telegram_id UNIQUE, first_name, username, created_at)
documents      (id, user_id, telegram_file_id, original_filename, document_type,
                raw_text, chunk_count, uploaded_at, processed_at)
health_records (id, user_id, document_id, document_type, document_date,
                primary_diagnosis, summary_json, created_at)
```

All helpers are synchronous; called from async handlers via `asyncio.to_thread()`.


## Agent Pipeline (Google ADK)

```
User input
    │
    ▼
SequentialAgent: guardia_pipeline
    │
    ├─ [1] SchemaExtractionAgent  (medgemma-4b-it via tool)
    │       Input:  raw document text
    │       Output: HealthRecord JSON → session.state["extraction"]
    │
    ├─ [2] ContextRetrievalAgent  (gemini-2.0-flash)
    │       Input:  user query + {extraction}
    │       Tools:  vector_search_tool, sqlite_search_tool
    │       Output: formatted context string → session.state["context"]
    │
    ├─ [3] IntelligentCaregiverAgent  (medgemma-4b-it via tool)
    │       Input:  {context} + user query
    │       Output: plain-language reasoning → session.state["reasoning"]
    │
    └─ [4] ResponseComposer  (gemini-2.0-flash)
            Input:  {reasoning}
            Output: Telegram-formatted message + disclaimer → session.state["final"]
```

**Key architectural decision — MedGemma as FunctionTool:** Because Google ADK's model registry routes models through the Generative AI API (not Vertex AI Model Garden endpoints), MedGemma is invoked as a `FunctionTool` (`medgemma_reason`) rather than as the `LlmAgent.model` parameter. Agents 1 and 3 use `gemini-2.0-flash` as their ADK model and call this tool to get MedGemma's domain-specific output. This keeps ADK orchestration intact while leveraging MedGemma where needed.

**Per-user isolation:** Each user gets a dedicated ChromaDB collection (`user_{telegram_id}`) — no metadata-filter risk of cross-user data leakage.

**ADK session management:** `InMemorySessionService` is sufficient since real persistence is in SQLite + ChromaDB. Sessions are keyed by `str(telegram_user_id)`.


## Telegram Handlers

| Trigger | Handler | Core logic |
|---|---|---|
| `/start` | `handle_start` | Upsert user in SQLite, send welcome |
| `/help` | `handle_help` | Usage guide with example queries |
| `/records` | `handle_records` | Format user's SQLite health records |
| PDF upload | `handle_document` | Extract → chunk → embed → store → run pipeline → reply |
| Text message | `handle_text_query` | Retrieve context → run pipeline → reply |

**Document upload flow:**
1. Download PDF via `bot.get_file()`
2. `extractor.extract_text(path)` → `(text, used_ocr)`
3. `chunker.chunk_text(text)` → `chunks[]`
4. `vector_store.embed_texts(chunks)` + `add_document_chunks()`
5. `run_pipeline(user_id, session_id="doc_"+file_id, message="DOCUMENT_UPLOAD\n\n"+text[:8000])`
6. Parse `session.state["extraction"]` → save `HealthRecord` to SQLite
7. Reply with `session.state["final"]`


## Prompt Strategy

**Schema Extraction:** Strict JSON-only output. System prompt defines all 7 document types and the full JSON schema. Zero hallucination tolerance — `null` for missing fields.

**Caregiver:** Grounded-only responses. System prompt: "Base ALL answers on the provided document context. Never diagnose beyond what documents state." Target 150–300 words per response.

**Composer:** Formats `{reasoning}` into Telegram-friendly text. Always appends:
> ⚠️ This information is educational only. Always consult your healthcare provider for medical decisions.


## Implementation Order

### Phase 1 — Foundation
1. Update `pyproject.toml` → `uv sync`
2. Implement `config.py`, `schemas/health.py`
3. Implement `db/sqlite.py` — tables + CRUD
4. Telegram skeleton (`bot.py` + stub handlers in `handlers.py`) — verify `/start` works

### Phase 2 — Document Processing
5. `document/extractor.py` — pymupdf + pytesseract fallback
6. `document/chunker.py` — overlapping chunker
7. `db/vector_store.py` — ChromaDB + text-embedding-004 via Vertex AI

### Phase 3 — Agent Pipeline
8. `prompts/` — write and test extraction + caregiver prompts directly against Vertex AI
9. `agents/tools.py` — `vector_search` and `sqlite_get_records` FunctionTools
10. Individual agents (`schema_extraction.py`, `context_retrieval.py`, `caregiver.py`, `composer.py`)
11. `agents/pipeline.py` — `SequentialAgent` wiring; test with `runner.run_async()`

### Phase 4 — Integration
12. Wire document upload handler end-to-end (PDF → pipeline → reply)
13. Wire text query handler end-to-end
14. Implement `/records` command

### Phase 5 — Polish
15. Error handling in all handlers (extraction failure, empty doc, API timeout)
16. Demo test: 3 document types uploaded, 5 representative questions, 2-user isolation check


## Verification / Demo Scenario

1. Start bot locally: `uv run python main.py`
2. Send `/start` → receive welcome message
3. Upload a lab result PDF → bot replies with plain-language summary and stores record
4. Upload a discharge summary PDF → bot summarizes findings and discharge instructions
5. Ask "What medications was I prescribed?" → bot retrieves from stored records and answers
6. Ask "What should I watch out for?" → bot lists warning signs from uploaded documents
7. Send `/records` → bot shows structured summary of all stored health records
8. Verify a second Telegram account sees no data from the first user


## Implementation Notes (deviations from original plan)

### ChromaDB → SQLite + numpy vector store
ChromaDB 0.5+ uses pydantic v1 internally, which is incompatible with Python 3.14.
Replaced with a custom `embeddings` table in SQLite and numpy cosine similarity search.
Same interface — no changes required in handlers or pipeline code.

### Single unified pipeline
ADK enforces that each `LlmAgent` can belong to only one `SequentialAgent` parent.
The planned two-pipeline approach (document pipeline + query pipeline sharing agents)
raises a `ValidationError` at construction time. Solution: one unified `guardia_pipeline`
where `SchemaExtractionAgent` detects the `DOCUMENT_UPLOAD` prefix and outputs `{}`
for plain text queries, adding negligible overhead.
