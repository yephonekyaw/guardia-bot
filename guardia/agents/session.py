"""
Shared session infrastructure for all Guardia pipelines.

Provides:
  - APP_NAME and _session_service (shared across all runners)
  - PipelineResult dataclass
  - run_pipeline() — generic execution helper used by each pipeline module
  - delete_user_sessions() — clears all in-memory sessions for a user
"""

import logging
from dataclasses import dataclass, field

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types as genai_types

logger = logging.getLogger(__name__)

APP_NAME = "guardia"

# Single session service shared by all pipeline runners so that sessions are
# addressable regardless of which runner created them.
_session_service = InMemorySessionService()


@dataclass
class PipelineResult:
    final: str = ""
    extraction: dict = field(default_factory=dict)
    reasoning: str = ""
    error: str = ""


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


async def run_pipeline(
    runner: Runner,
    telegram_user_id: int,
    session_id: str,
    message: str,
    initial_state: dict,
) -> PipelineResult:
    """Execute a pipeline runner and return the final session state."""
    user_id_str = str(telegram_user_id)

    await _session_service.create_session(
        app_name=APP_NAME,
        user_id=user_id_str,
        session_id=session_id,
        state=initial_state,
    )

    try:
        async for _event in runner.run_async(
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
            extraction=state.get("extraction", {}),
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
