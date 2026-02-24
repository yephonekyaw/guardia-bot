"""
Guardia Agent Pipeline

A single SequentialAgent pipeline handles both document uploads and text queries:

  SchemaExtraction → ContextRetrieval → Caregiver → Composer

SchemaExtraction detects the "DOCUMENT_UPLOAD" prefix and returns `{}` for plain
queries, so all four agents run in every case with negligible extra cost for queries.

Public API:
  - run_document_pipeline(telegram_user_id, db_user_id, text) -> PipelineResult
  - run_query_pipeline(telegram_user_id, db_user_id, query)  -> PipelineResult
"""

import logging
import uuid
from dataclasses import dataclass

from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools import FunctionTool
from google.genai import types as genai_types

from guardia.agents.tools import medgemma_reason, sqlite_get_records, vector_search
from guardia.config import settings
from guardia.prompts.caregiver import CAREGIVER_SYSTEM_PROMPT, COMPOSER_SYSTEM_PROMPT
from guardia.prompts.schema_extraction import SYSTEM_PROMPT as SE_SYSTEM_PROMPT

logger = logging.getLogger(__name__)

APP_NAME = "guardia"

# ---------------------------------------------------------------------------
# Build the pipeline (agents must have exactly one parent, so one pipeline only)
# ---------------------------------------------------------------------------

_medgemma_tool = FunctionTool(func=medgemma_reason)
_vector_search_tool = FunctionTool(func=vector_search)
_sqlite_get_records_tool = FunctionTool(func=sqlite_get_records)

_schema_extraction_agent = LlmAgent(
    name="schema_extraction_agent",
    model=settings.orchestration_model,
    instruction=f"""\
You are the medical schema extraction coordinator for the Guardia health assistant.

Your task:
1. Check whether the user message starts with "DOCUMENT_UPLOAD".
   - If YES: extract structured medical information from the document using MedGemma.
   - If NO (conversational query): output exactly the string {{}} and stop.

When processing a DOCUMENT_UPLOAD:
- Strip the "DOCUMENT_UPLOAD" prefix to get the raw document text.
- Call the `medgemma_reason` tool with:
    - system_instruction: the extraction system prompt shown below
    - prompt: the following text, with the actual document content inserted after \
"--- DOCUMENT START ---":

      Extract structured medical information from the following document.
      Return ONLY the JSON object, with no other text.

      --- DOCUMENT START ---
      [insert full document text here]
      --- DOCUMENT END ---

- Return ONLY the JSON object from MedGemma. No extra text.

Extraction system prompt for medgemma_reason:
---
{SE_SYSTEM_PROMPT}
---

IMPORTANT: Your final response must be ONLY valid JSON (or {{}}).
""",
    tools=[_medgemma_tool],
    output_key="extraction",
)

_context_retrieval_agent = LlmAgent(
    name="context_retrieval_agent",
    model=settings.orchestration_model,
    instruction="""\
You are the context retrieval agent for the Guardia health assistant.

Gather all relevant medical context using the available tools, then output a \
single formatted context block.

Steps:
1. Read the user message to understand what is being asked.
   - DOCUMENT_UPLOAD: search for context related to {extraction}.
   - Otherwise: search for context related to the user's question.

2. Call `vector_search` with an appropriate query (up to 8 results).

3. Call `sqlite_get_records` to get structured health records.

4. Combine results into a context block with these sections:
   ## Relevant Document Sections
   [vector chunks here]

   ## Structured Health Records
   [structured records here]

Output ONLY the context block. No preamble.

Extraction from previous step: {extraction}
""",
    tools=[_vector_search_tool, _sqlite_get_records_tool],
    output_key="context",
)

_caregiver_agent = LlmAgent(
    name="caregiver_agent",
    model=settings.orchestration_model,
    instruction=f"""\
You are the intelligent caregiver coordinator for the Guardia health assistant.

Use MedGemma to generate a compassionate, plain-language explanation grounded \
in the patient's medical context.

The retrieved medical context is:
{{context}}

Steps:
1. Determine whether the user message is a DOCUMENT_UPLOAD or a direct question.

2a. For DOCUMENT_UPLOAD — call `medgemma_reason` with:
    - system_instruction: the caregiver system prompt shown below
    - prompt: "The patient has just shared a new medical document. Summarise it \
for them in plain language — what it says, what it means for their health, and \
anything they should be aware of or act on.\\n\\nMEDICAL CONTEXT:\\n{{context}}"

2b. For a direct question — call `medgemma_reason` with:
    - system_instruction: the caregiver system prompt shown below
    - prompt: "The patient has asked the following:\\n\\n[user's question here]\
\\n\\nTheir medical context is below. Base your answer entirely on this.\
\\n\\nMEDICAL CONTEXT:\\n{{context}}"
    Replace [user's question here] with the actual question from the user message.

3. Return ONLY MedGemma's response text.

Caregiver system prompt for medgemma_reason:
---
{CAREGIVER_SYSTEM_PROMPT}
---
""",
    tools=[_medgemma_tool],
    output_key="reasoning",
)

_composer_agent = LlmAgent(
    name="composer_agent",
    model=settings.orchestration_model,
    instruction=f"""\
{COMPOSER_SYSTEM_PROMPT}

Format the following explanation for Telegram and output the result. Do not add any emoji.

{{reasoning}}
""",
    output_key="final",
)

_pipeline = SequentialAgent(
    name="guardia_pipeline",
    sub_agents=[
        _schema_extraction_agent,
        _context_retrieval_agent,
        _caregiver_agent,
        _composer_agent,
    ],
)

_session_service = InMemorySessionService()
_runner = Runner(
    agent=_pipeline,
    app_name=APP_NAME,
    session_service=_session_service,
)


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class PipelineResult:
    final: str = ""
    extraction: str = "{}"
    reasoning: str = ""
    error: str = ""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def run_document_pipeline(
    telegram_user_id: int,
    db_user_id: int,
    text: str,
) -> PipelineResult:
    """Run the pipeline for a newly uploaded medical document."""
    session_id = f"doc_{telegram_user_id}_{uuid.uuid4().hex[:8]}"
    message = f"DOCUMENT_UPLOAD\n\n{text[: settings.max_doc_chars]}"
    return await _run(
        telegram_user_id=telegram_user_id,
        db_user_id=db_user_id,
        session_id=session_id,
        message=message,
    )


async def run_query_pipeline(
    telegram_user_id: int,
    db_user_id: int,
    query: str,
) -> PipelineResult:
    """Run the pipeline for a text query about stored health records."""
    session_id = f"query_{telegram_user_id}_{uuid.uuid4().hex[:8]}"
    return await _run(
        telegram_user_id=telegram_user_id,
        db_user_id=db_user_id,
        session_id=session_id,
        message=query,
    )


async def delete_user_sessions(telegram_user_id: int) -> None:
    """Delete all in-memory ADK sessions for this user."""
    user_id_str = str(telegram_user_id)
    try:
        response = await _session_service.list_sessions(
            app_name=APP_NAME, user_id=user_id_str
        )
        for session in response.sessions:
            await _session_service.delete_session(
                app_name=APP_NAME,
                user_id=user_id_str,
                session_id=session.id,
            )
    except Exception:
        pass  # No sessions to clean up


async def _run(
    telegram_user_id: int,
    db_user_id: int,
    session_id: str,
    message: str,
) -> PipelineResult:
    user_id_str = str(telegram_user_id)

    await _session_service.create_session(
        app_name=APP_NAME,
        user_id=user_id_str,
        session_id=session_id,
        state={
            "telegram_user_id": str(telegram_user_id),
            "db_user_id": str(db_user_id),
            "extraction": "{}",
            "context": "",
            "reasoning": "",
            "final": "",
        },
    )

    try:
        async for _event in _runner.run_async(
            user_id=user_id_str,
            session_id=session_id,
            new_message=genai_types.Content(
                role="user",
                parts=[genai_types.Part(text=message)],
            ),
        ):
            pass  # State updates happen automatically as agents run

        session = await _session_service.get_session(
            app_name=APP_NAME,
            user_id=user_id_str,
            session_id=session_id,
        )
        state = session.state if session else {}

        return PipelineResult(
            final=state.get("final", ""),
            extraction=state.get("extraction", "{}"),
            reasoning=state.get("reasoning", ""),
        )

    except Exception as e:
        logger.error(
            f"Pipeline error for user {telegram_user_id}: {e}", exc_info=True
        )
        return PipelineResult(
            error=str(e),
            final=(
                "I encountered an error processing your request. "
                "Please try again later.\n\n"
            ),
        )
