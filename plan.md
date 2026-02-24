# Guardia Bot — Design Document

## Overview

Guardia is a Telegram chatbot for the Kaggle MedGemma hackathon. It accepts medical PDFs
(radiology reports, lab results, discharge summaries, prescriptions, clinical notes, chronic
disease reports), processes them through a MedGemma-powered agentic pipeline, and returns
compassionate plain-language explanations. All data persists per-user in SQLite + ChromaDB.

**Stack:**
- Telegram: `python-telegram-bot` (polling)
- Agents: Google ADK (`google-adk`) — `LlmAgent` + `SequentialAgent`
- Orchestration model: `gemini-2.0-flash` via Vertex AI (`GOOGLE_GENAI_USE_VERTEXAI=1`)
- Medical reasoning: MedGemma via Vertex AI dedicated endpoint, called as a `FunctionTool`
- Vector store: ChromaDB (persistent, per-user collections), Python 3.12 required
- Structured storage: SQLite
- Embeddings: `text-embedding-004` via Vertex AI
- PDF extraction: `pymupdf` (digital) + `pytesseract` (OCR fallback)
- Python: 3.12.12 (ChromaDB is incompatible with 3.14+)

**Run:**
```bash
uv run python main.py
```

**Required `.env`:**
```
TELEGRAM_TOKEN=...
GCP_PROJECT=...
GCP_REGION=us-central1
MEDGEMMA_ENDPOINT_ID=...
GOOGLE_APPLICATION_CREDENTIALS=/absolute/path/to/service-account.json
```

---

## Project Structure

```
guardia-bot/
├── main.py                         # Entry point: sets env vars, inits DB, starts polling
├── pyproject.toml                  # Dependencies (requires-python = ">=3.12")
├── .env                            # Secrets (git-ignored)
├── guardia/
│   ├── config.py                   # pydantic-settings Settings; ensure_data_dirs()
│   ├── schemas/
│   │   └── health.py               # All Pydantic models (see schema section below)
│   ├── db/
│   │   ├── sqlite.py               # SQLite CRUD (users, documents, health_records)
│   │   └── vector_store.py         # ChromaDB: per-user collections + Vertex AI embeddings
│   ├── document/
│   │   ├── extractor.py            # PDF → text (pymupdf + pytesseract OCR fallback)
│   │   └── chunker.py              # Overlapping character-based text chunker
│   ├── prompts/
│   │   ├── schema_extraction.py    # SYSTEM_PROMPT (type-specific) + DOC_SCHEMA_EXTRACTION_INSTRUCTION
│   │   ├── context_retrieval.py    # DOC_CONTEXT_RETRIEVAL_INSTRUCTION, QUERY_CONTEXT_RETRIEVAL_INSTRUCTION
│   │   ├── caregiver.py            # CAREGIVER_SYSTEM_PROMPT, DOC_CAREGIVER_INSTRUCTION, QUERY_CAREGIVER_INSTRUCTION
│   │   └── composer.py             # COMPOSER_SYSTEM_PROMPT, COMPOSER_INSTRUCTION
│   ├── agents/
│   │   ├── tools.py                # FunctionTools: medgemma_reason, vector_search, sqlite_get_records
│   │   ├── session.py              # Shared: APP_NAME, _session_service, PipelineResult, run_pipeline(), delete_user_sessions()
│   │   ├── doc_pipeline.py         # Document pipeline: 4 agents + runner + run_document_pipeline()
│   │   ├── query_pipeline.py       # Query pipeline: 3 agents + runner + run_query_pipeline()
│   │   └── pipeline.py             # Thin re-exporter: public API for handlers
│   └── telegram/
│       ├── bot.py                  # Application builder + handler registration
│       └── handlers.py             # /start /help /records /delete + PDF upload + text query
└── data/                           # Runtime data (git-ignored)
    ├── guardia.db
    └── chroma/
```

---

## Pydantic Schemas (`guardia/schemas/health.py`)

`HealthRecord` uses a common header plus one type-specific nested model.
All other nested fields are `None`.

```
HealthRecord
├── document_type: DocumentType          (enum)
├── document_date: str | None            (ISO YYYY-MM-DD)
├── patient_name, physician_name, facility_name: str | None
├── primary_finding: str | None          (one plain-language sentence for /records display)
├── extraction_notes: str | None
│
├── radiology: RadiologyDetails | None       ← RADIOLOGY_REPORT
├── lab_test: LabTestDetails | None          ← LABORATORY_TEST
├── discharge: DischargeSummaryDetails | None ← DISCHARGE_SUMMARY
├── prescription: PrescriptionDetails | None  ← PRESCRIPTION
├── clinical_visit: ClinicalVisitDetails | None ← CLINICAL_VISIT_NOTE
└── chronic_monitoring: ChronicDiseaseDetails | None ← CHRONIC_DISEASE_MONITORING
```

**Type-specific models:**

| Type | Nested model | Key fields |
|---|---|---|
| RADIOLOGY_REPORT | `RadiologyDetails` | modality, body_region, clinical_indication, technique, findings, impression, recommendation, comparison_study, incidental_findings[], is_critical |
| LABORATORY_TEST | `LabTestDetails` + `LabResult` | panel_name, collection_date, lab_name, results[{test_name, value, unit, reference_range, is_abnormal, is_critical}], critical_values[], overall_interpretation |
| DISCHARGE_SUMMARY | `DischargeSummaryDetails` + `DischargedMedication` + `FollowUpAppointment` | admission/discharge dates, length_of_stay_days, discharge_diagnoses[], procedures_performed[], hospital_course, discharge_condition, discharge_medications[{…, is_new}], medications_stopped[], follow_up_appointments[{provider, specialty, timeframe, reason}], activity/diet restrictions, wound_care, warning_signs[] |
| PRESCRIPTION | `PrescriptionDetails` + `PrescribedMedication` | prescriber_name/specialty, medications[{name, brand_name, dosage, form, route, frequency, duration, quantity, refills, instructions, warnings[], reason}], diagnosis_reason, pharmacy_notes |
| CLINICAL_VISIT_NOTE | `ClinicalVisitDetails` + `VitalSigns` + `ActiveDiagnosis` | visit_date/type, chief_complaint, vital_signs{bp, hr, rr, temp, spo2, weight, height, bmi}, diagnoses[{name, icd_code, status}], clinical_assessment, treatment_plan, medications_prescribed[], tests_ordered[], referrals[], follow_up_instructions |
| CHRONIC_DISEASE_MONITORING | `ChronicDiseaseDetails` + `MonitoringMetric` | condition, monitoring_date, metrics[{metric_name, value, unit, target_range, previous_value, trend}], medication_adherence, lifestyle_factors, complications_assessed[], management_changes[], next_monitoring_date, specialist_recommendations |

---

## SQLite Schema (`guardia/db/sqlite.py`)

```sql
users          (id, telegram_id UNIQUE, first_name, username, created_at)
documents      (id, user_id, telegram_file_id, original_filename, document_type,
                raw_text, chunk_count, uploaded_at, processed_at)
health_records (id, user_id, document_id, document_type, document_date,
                primary_diagnosis, summary_json, created_at)
```

`summary_json` stores the full `HealthRecord.model_dump_json(exclude_none=True)` —
includes all type-specific nested data.
All helpers are synchronous; called from async handlers via `asyncio.to_thread()`.

---

## Agent Pipelines (Google ADK)

Two dedicated `SequentialAgent` pipelines share a single `InMemorySessionService`.
Each pipeline has its own `LlmAgent` instances (ADK requires each agent to have exactly
one parent `SequentialAgent`).

### Document Pipeline — `guardia/agents/doc_pipeline.py`

```
PDF text (up to 8000 chars)
    │
    ▼
[1] doc_schema_extraction_agent   (gemini-2.0-flash + medgemma_reason tool)
    output_schema=HealthRecord    ← ADK validates JSON against Pydantic model
    output_key="extraction"       → session.state["extraction"] = dict
    │
    ▼
[2] doc_context_retrieval_agent   (gemini-2.0-flash)
    Tools: vector_search, sqlite_get_records
    Uses {extraction} from state
    output_key="context"          → session.state["context"]
    │
    ▼
[3] doc_caregiver_agent           (gemini-2.0-flash + medgemma_reason tool)
    Uses {context} from state
    output_key="reasoning"        → session.state["reasoning"]
    │
    ▼
[4] doc_composer_agent            (gemini-2.0-flash)
    Uses {reasoning} from state
    output_key="final"            → session.state["final"]
```

### Query Pipeline — `guardia/agents/query_pipeline.py`

```
User's question
    │
    ▼
[1] query_context_retrieval_agent  (gemini-2.0-flash)
    Tools: vector_search, sqlite_get_records
    output_key="context"           → session.state["context"]
    │
    ▼
[2] query_caregiver_agent          (gemini-2.0-flash + medgemma_reason tool)
    Uses {context} from state
    output_key="reasoning"         → session.state["reasoning"]
    │
    ▼
[3] query_composer_agent           (gemini-2.0-flash)
    Uses {reasoning} from state
    output_key="final"             → session.state["final"]
```

### Shared Session Infrastructure — `guardia/agents/session.py`

- `APP_NAME = "guardia"`
- `_session_service = InMemorySessionService()` — single instance shared by both runners
- `PipelineResult` dataclass: `final: str`, `extraction: dict`, `reasoning: str`, `error: str`
- `run_pipeline(runner, telegram_user_id, session_id, message, initial_state)` — generic
  execution helper; creates session, drives runner, returns `PipelineResult`
- `delete_user_sessions(telegram_user_id)` — lists + deletes all sessions for a user

### Key Architectural Decisions

**MedGemma as FunctionTool:** ADK's model registry can only route to standard Gemini
endpoints. MedGemma (deployed via Vertex AI Model Garden) uses a dedicated endpoint with
OpenAI-compatible chatCompletions format:
```python
instances = [{"@requestFormat": "chatCompletions", "messages": [...], "max_tokens": 1024}]
response = endpoint.predict(instances=instances, use_dedicated_endpoint=True)
text = response.predictions[0]["choices"][0]["message"]["content"]
```
Agents use `gemini-2.0-flash` as their ADK model and call `medgemma_reason` as a tool.

**`output_schema=HealthRecord` on the extraction agent:** ADK validates the extraction
agent's final reply against `HealthRecord` via `model_validate_json()` before storing as
a dict in session state. This works because the project uses Gemini 2.0+ on Vertex AI —
the only configuration where `output_schema` and `tools` can coexist.

**Per-user ChromaDB isolation:** Each user gets a dedicated collection `user_{telegram_id}`.
No cross-user data leakage risk from metadata filters.

**Python 3.12:** ChromaDB 0.5+ is incompatible with Python 3.14 due to pydantic v1 internal
settings. Project pins to Python 3.12 via `.python-version`.

---

## Prompts (`guardia/prompts/`)

| File | Contents |
|---|---|
| `schema_extraction.py` | `SYSTEM_PROMPT` — 3-step extraction: classify type → fill common fields → fill ONE type-specific nested object. Full JSON schema provided for all 6 types. `DOC_SCHEMA_EXTRACTION_INSTRUCTION` — LlmAgent instruction that embeds the system prompt and instructs the agent to call `medgemma_reason`. |
| `context_retrieval.py` | `DOC_CONTEXT_RETRIEVAL_INSTRUCTION` — searches using extraction results + prior records. `QUERY_CONTEXT_RETRIEVAL_INSTRUCTION` — searches using the user's question. |
| `caregiver.py` | `CAREGIVER_SYSTEM_PROMPT` — warm personal caregiver persona, grounded-only responses, 150–300 words. `DOC_CAREGIVER_INSTRUCTION` — document summary prompt. `QUERY_CAREGIVER_INSTRUCTION` — Q&A prompt. |
| `composer.py` | `COMPOSER_SYSTEM_PROMPT` — Telegram Markdown formatting, no emoji, disclaimer as plain prose. `COMPOSER_INSTRUCTION` — used by both pipelines. |

---

## Telegram Handlers (`guardia/telegram/handlers.py`)

| Trigger | Handler | Core logic |
|---|---|---|
| `/start` | `handle_start` | Upsert user, send welcome |
| `/help` | `handle_help` | Usage guide with example questions |
| `/records` | `handle_records` | Format `health_records` from SQLite |
| `/delete` | `handle_delete` | Two-step: warn → `/delete confirm` erases all data |
| PDF upload | `handle_document` | Download → extract → chunk → embed → pipeline → store → reply |
| Text message | `handle_text_query` | Query pipeline → reply |

**Document upload flow:**
1. Download PDF via `bot.get_file()`
2. `extractor.extract_text(path)` → `(text, used_ocr)`
3. `chunker.chunk_text(text)` → `chunks[]`
4. `vector_store.add_document_chunks(telegram_id, doc_id, chunks)`
5. `run_document_pipeline(telegram_user_id, db_user_id, text)`
6. `HealthRecord.model_validate(result.extraction)` → store to SQLite
7. Reply with `result.final` (Markdown → fallback to plain text on parse error)

**`/delete confirm` flow:**
1. `db.delete_user_data(telegram_id)` — removes all SQLite rows
2. `vector_store.delete_user_collection(telegram_id)` — drops ChromaDB collection
3. `delete_user_sessions(telegram_user_id)` — clears in-memory ADK sessions

---

## Verification / Demo Scenario

```bash
uv run python main.py
```

1. `/start` → warm welcome message
2. Upload a lab result PDF → bot explains results in plain language; stores `LabTestDetails`
3. Upload a radiology report → bot explains impression + any incidental findings
4. Upload a discharge summary → bot summarises hospital course, new medications, warning signs
5. Ask "What medications am I taking?" → query pipeline retrieves from ChromaDB + SQLite
6. Ask "What should I watch out for?" → answers with type-specific warning signs
7. `/records` → one-line `primary_finding` per document in chronological order
8. `/delete confirm` → all data erased; confirmation message
9. Upload same PDF again for second Telegram account → no data from first user visible
