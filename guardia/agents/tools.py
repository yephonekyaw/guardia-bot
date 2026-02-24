"""
ADK FunctionTools used by the pipeline agents.

- medgemma_reason: Calls MedGemma via a Kaggle notebook + ngrok HTTP server.
- vector_search: Retrieves relevant chunks from the user's ChromaDB collection.
- sqlite_get_records: Returns structured health records from SQLite.
"""

import json
import logging

import requests
from google.adk.tools.tool_context import ToolContext

from guardia.config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# MedGemma helper
# ---------------------------------------------------------------------------

def _call_medgemma(prompt: str, system_instruction: str = "") -> str:
    """
    Low-level call to the FastAPI MedGemma server running on Kaggle via ngrok.

    POST /predict expects: {"system_instruction": str, "prompt": str, "max_tokens": int}
    Returns: {"content": str}
    """
    url = settings.medgemma_base_url.rstrip("/") + "/predict"
    payload = {
        "system_instruction": system_instruction,
        "prompt": prompt,
        "max_tokens": 1024,
    }
    response = requests.post(url, json=payload, timeout=120)
    response.raise_for_status()
    return response.json()["content"]


# ---------------------------------------------------------------------------
# ADK FunctionTools
# ---------------------------------------------------------------------------

def medgemma_reason(prompt: str, system_instruction: str = "") -> dict:
    """
    Call MedGemma, a medical-domain AI, with a prompt and optional system instruction.

    Use this for medical document analysis, extraction, and patient-friendly explanations.

    Args:
        prompt: The medical text or question to analyse.
        system_instruction: Optional system prompt to guide the model's behaviour.

    Returns:
        dict with key "response" containing MedGemma's text output.
    """
    try:
        text = _call_medgemma(prompt=prompt, system_instruction=system_instruction)
        return {"response": text}
    except Exception as e:
        logger.error(f"MedGemma call failed: {e}")
        return {"response": f"Error calling MedGemma: {e}", "error": True}


def vector_search(
    query: str,
    tool_context: ToolContext,
    n_results: int = 5,
) -> dict:
    """
    Search the patient's medical document vector store for relevant information.

    Args:
        query: Search query to find relevant document sections.
        n_results: Number of results to return (default 5).
        tool_context: Injected by ADK; provides access to session state.

    Returns:
        dict with key "chunks" containing a list of relevant text passages.
    """
    from guardia.db import vector_store

    telegram_user_id = (
        tool_context.state.get("telegram_user_id") if tool_context else None
    )
    if not telegram_user_id:
        return {"chunks": [], "error": "No user ID in session state"}

    try:
        chunks = vector_store.search_documents(
            telegram_id=int(telegram_user_id),
            query=query,
            n_results=n_results,
        )
        return {"chunks": chunks, "count": len(chunks)}
    except Exception as e:
        logger.error(f"vector_search failed: {e}")
        return {"chunks": [], "error": str(e)}


def sqlite_get_records(tool_context: ToolContext) -> dict:
    """
    Retrieve the patient's structured health records from the database.

    Args:
        tool_context: Injected by ADK; provides access to session state.

    Returns:
        dict with key "records" containing a list of health record summaries.
    """
    from guardia.db import sqlite as db

    db_user_id = (
        tool_context.state.get("db_user_id") if tool_context else None
    )
    if not db_user_id:
        return {"records": [], "error": "No db_user_id in session state"}

    try:
        records = db.get_user_health_records(int(db_user_id))

        formatted = []
        for rec in records:
            details: dict = {}
            if rec.get("summary_json"):
                try:
                    details = json.loads(rec["summary_json"])
                except json.JSONDecodeError:
                    pass

            formatted.append(
                {
                    "document_type": rec.get("document_type"),
                    "document_date": rec.get("document_date"),
                    "primary_diagnosis": rec.get("primary_diagnosis"),
                    "filename": rec.get("original_filename"),
                    "created_at": rec.get("created_at"),
                    "details": details,
                }
            )

        return {"records": formatted, "count": len(formatted)}
    except Exception as e:
        logger.error(f"sqlite_get_records failed: {e}")
        return {"records": [], "error": str(e)}
