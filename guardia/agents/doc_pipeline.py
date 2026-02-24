"""
Guardia document pipeline: SchemaExtraction → ContextRetrieval → Caregiver → Composer

Handles newly uploaded medical documents. Runs schema extraction first, then
retrieves the patient's prior context before generating a plain-language summary.
"""

import uuid

from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.runners import Runner
from google.adk.tools.function_tool import FunctionTool

from guardia.agents.session import APP_NAME, PipelineResult, _session_service, run_pipeline
from guardia.agents.tools import medgemma_reason, sqlite_get_records, vector_search
from guardia.config import settings
from guardia.schemas.health import HealthRecord
from guardia.prompts.caregiver import DOC_CAREGIVER_INSTRUCTION
from guardia.prompts.composer import COMPOSER_INSTRUCTION
from guardia.prompts.context_retrieval import DOC_CONTEXT_RETRIEVAL_INSTRUCTION
from guardia.prompts.schema_extraction import DOC_SCHEMA_EXTRACTION_INSTRUCTION

# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

_medgemma_tool = FunctionTool(func=medgemma_reason)
_vector_search_tool = FunctionTool(func=vector_search)
_sqlite_get_records_tool = FunctionTool(func=sqlite_get_records)

# ---------------------------------------------------------------------------
# Agents
# ---------------------------------------------------------------------------

_schema_extraction_agent = LlmAgent(
    name="doc_schema_extraction_agent",
    model=settings.orchestration_model,
    instruction=DOC_SCHEMA_EXTRACTION_INSTRUCTION,
    tools=[_medgemma_tool],
    output_schema=HealthRecord,
    output_key="extraction",
)

_context_retrieval_agent = LlmAgent(
    name="doc_context_retrieval_agent",
    model=settings.orchestration_model,
    instruction=DOC_CONTEXT_RETRIEVAL_INSTRUCTION,
    tools=[_vector_search_tool, _sqlite_get_records_tool],
    output_key="context",
)

_caregiver_agent = LlmAgent(
    name="doc_caregiver_agent",
    model=settings.orchestration_model,
    instruction=DOC_CAREGIVER_INSTRUCTION,
    tools=[_medgemma_tool],
    output_key="reasoning",
)

_composer_agent = LlmAgent(
    name="doc_composer_agent",
    model=settings.orchestration_model,
    instruction=COMPOSER_INSTRUCTION,
    output_key="final",
)

# ---------------------------------------------------------------------------
# Pipeline and runner
# ---------------------------------------------------------------------------

_pipeline = SequentialAgent(
    name="guardia_doc_pipeline",
    sub_agents=[
        _schema_extraction_agent,
        _context_retrieval_agent,
        _caregiver_agent,
        _composer_agent,
    ],
)

_runner = Runner(
    agent=_pipeline,
    app_name=APP_NAME,
    session_service=_session_service,
)

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def run_document_pipeline(
    telegram_user_id: int,
    db_user_id: int,
    text: str,
) -> PipelineResult:
    """Process a newly uploaded medical document through the full pipeline."""
    session_id = f"doc_{telegram_user_id}_{uuid.uuid4().hex[:8]}"
    return await run_pipeline(
        runner=_runner,
        telegram_user_id=telegram_user_id,
        session_id=session_id,
        message=text[: settings.max_doc_chars],
        initial_state={
            "telegram_user_id": str(telegram_user_id),
            "db_user_id": str(db_user_id),
            "extraction": {},
            "context": "",
            "reasoning": "",
            "final": "",
        },
    )
