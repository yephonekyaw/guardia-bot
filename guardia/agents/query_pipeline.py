"""
Guardia query pipeline: ContextRetrieval → Caregiver → Composer

Handles free-text questions from the patient. Skips schema extraction and goes
directly to retrieving context, then answering the question through MedGemma.
"""

import uuid

from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.runners import Runner
from google.adk.tools.function_tool import FunctionTool

from guardia.agents.session import APP_NAME, PipelineResult, _session_service, run_pipeline
from guardia.agents.tools import medgemma_reason, sqlite_get_records, vector_search
from guardia.config import settings
from guardia.prompts.caregiver import QUERY_CAREGIVER_INSTRUCTION
from guardia.prompts.composer import COMPOSER_INSTRUCTION
from guardia.prompts.context_retrieval import QUERY_CONTEXT_RETRIEVAL_INSTRUCTION

# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

_medgemma_tool = FunctionTool(func=medgemma_reason)
_vector_search_tool = FunctionTool(func=vector_search)
_sqlite_get_records_tool = FunctionTool(func=sqlite_get_records)

# ---------------------------------------------------------------------------
# Agents
# ---------------------------------------------------------------------------

_context_retrieval_agent = LlmAgent(
    name="query_context_retrieval_agent",
    model=settings.orchestration_model,
    instruction=QUERY_CONTEXT_RETRIEVAL_INSTRUCTION,
    tools=[_vector_search_tool, _sqlite_get_records_tool],
    output_key="context",
)

_caregiver_agent = LlmAgent(
    name="query_caregiver_agent",
    model=settings.orchestration_model,
    instruction=QUERY_CAREGIVER_INSTRUCTION,
    tools=[_medgemma_tool],
    output_key="reasoning",
)

_composer_agent = LlmAgent(
    name="query_composer_agent",
    model=settings.orchestration_model,
    instruction=COMPOSER_INSTRUCTION,
    output_key="final",
)

# ---------------------------------------------------------------------------
# Pipeline and runner
# ---------------------------------------------------------------------------

_pipeline = SequentialAgent(
    name="guardia_query_pipeline",
    sub_agents=[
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

async def run_query_pipeline(
    telegram_user_id: int,
    db_user_id: int,
    query: str,
) -> PipelineResult:
    """Answer a free-text question using the patient's stored records."""
    session_id = f"query_{telegram_user_id}_{uuid.uuid4().hex[:8]}"
    return await run_pipeline(
        runner=_runner,
        telegram_user_id=telegram_user_id,
        session_id=session_id,
        message=query,
        initial_state={
            "telegram_user_id": str(telegram_user_id),
            "db_user_id": str(db_user_id),
            "context": "",
            "reasoning": "",
            "final": "",
        },
    )
