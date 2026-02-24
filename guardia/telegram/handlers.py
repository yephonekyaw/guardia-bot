"""
Telegram update handlers for Guardia Bot.
"""

import asyncio
import logging
from pathlib import Path

from telegram import Message, Update
from telegram.constants import ChatAction, ParseMode
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from guardia.agents.pipeline import (
    delete_user_sessions,
    run_document_pipeline,
    run_query_pipeline,
)
from guardia.config import settings
from guardia.db import sqlite as db
from guardia.db import vector_store
from guardia.db.vector_store import delete_user_collection
from guardia.document import chunker, extractor
from guardia.schemas.health import HealthRecord

logger = logging.getLogger(__name__)


async def _reply_md(message: Message, text: str) -> None:
    """Send with Markdown formatting; fall back to plain text if parsing fails."""
    try:
        await message.reply_text(text, parse_mode=ParseMode.MARKDOWN)
    except BadRequest:
        await message.reply_text(text)


WELCOME_MESSAGE = """\
Hello {name}, I'm Guardia — your personal health companion.

I'm here to help you make sense of your medical documents and keep track of your \
health over time. Whenever you receive a report, a lab result, a discharge summary, \
or a prescription, you can share it with me and I'll explain it in plain language.

You can also just talk to me. Ask about your records, your medications, what a \
diagnosis means, or what you should watch out for — I'll answer based on what \
your documents say.

To get started, send me a medical PDF or just ask a question.

Use /records to see your stored health records, or /help for guidance.

Please remember that I'm here for information and support, not to replace your \
healthcare provider. Always speak with your doctor for medical decisions.\
"""

HELP_MESSAGE = """\
*How to use Guardia*

*Sharing documents*
Send me any medical PDF — radiology reports, lab results, discharge summaries, \
prescriptions, clinical notes, or chronic disease monitoring records. I'll read \
the document, explain what it says in plain language, and save the key information \
to your records.

Scanned documents are supported too, though accuracy depends on the scan quality.

*Asking questions*
You can ask me anything about your health records at any time. For example:
- "What medications am I taking?"
- "What were my last blood test results?"
- "What should I watch out for after my discharge?"
- "What does my diagnosis mean?"
- "When is my follow-up?"

*Commands*
/records — View a summary of your stored health records
/help — This guide
/start — Restart and see the welcome message
/delete — Permanently delete all your data from Guardia (use with caution!)

Please remember that Guardia is here for information and support. \
For medical decisions, always speak with your healthcare provider.\
"""


async def handle_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not update.message:
        return

    user = update.effective_user
    await asyncio.to_thread(
        db.upsert_user,
        telegram_id=user.id,
        first_name=user.first_name or "there",
        username=user.username,
    )
    await update.message.reply_text(
        WELCOME_MESSAGE.format(name=user.first_name or "there"),
        parse_mode=ParseMode.MARKDOWN,
    )


async def handle_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    await update.message.reply_text(HELP_MESSAGE, parse_mode=ParseMode.MARKDOWN)


async def handle_records(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or not update.message:
        return

    user = update.effective_user
    db_user = await asyncio.to_thread(db.get_user_by_telegram_id, user.id)

    if not db_user:
        await update.message.reply_text(
            "You don't have any records saved yet. "
            "Send me a medical PDF and I'll read it and store the key information for you."
        )
        return

    summary = await asyncio.to_thread(db.get_user_records_formatted, db_user["id"])
    await update.message.reply_text(
        f"*Your health records*\n\n{summary}",
        parse_mode=ParseMode.MARKDOWN,
    )


async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle an uploaded PDF document."""
    if not update.effective_user or not update.message:
        return

    user = update.effective_user
    message = update.message
    document = message.document

    if document is None:
        return

    if document.mime_type != "application/pdf":
        await message.reply_text(
            "I can read PDF files. Please send your document as a PDF and I'll take a look."
        )
        return

    await message.reply_text(
        "I've received your document. Give me a moment to read through it..."
    )
    await context.bot.send_chat_action(
        chat_id=message.chat_id, action=ChatAction.TYPING
    )

    db_user_id = await asyncio.to_thread(
        db.upsert_user,
        telegram_id=user.id,
        first_name=user.first_name or "there",
        username=user.username,
    )

    # Download the PDF
    downloads_dir = Path(settings.downloads_dir)
    downloads_dir.mkdir(parents=True, exist_ok=True)
    file_path = downloads_dir / f"{document.file_id}.pdf"

    try:
        tg_file = await context.bot.get_file(document.file_id)
        await tg_file.download_to_drive(str(file_path))
    except Exception as e:
        logger.error(f"Failed to download file {document.file_id}: {e}")
        await message.reply_text(
            "Something went wrong downloading your file. Please try sending it again."
        )
        return

    # Extract text
    try:
        text, used_ocr = await asyncio.to_thread(extractor.extract_text, file_path)
    except Exception as e:
        logger.error(f"Text extraction failed for {file_path}: {e}")
        await message.reply_text(
            "I wasn't able to read that PDF. "
            "Please make sure it's a valid file and try again."
        )
        file_path.unlink(missing_ok=True)
        return
    finally:
        file_path.unlink(missing_ok=True)

    if not text.strip():
        await message.reply_text(
            "I wasn't able to extract any text from that document. "
            "Please check that it contains readable content."
        )
        return

    if used_ocr:
        await message.reply_text(
            "This looks like a scanned document, so I used OCR to read it. "
            "The accuracy should be good, but may vary for handwritten or low-quality scans."
        )

    chunks = await asyncio.to_thread(chunker.chunk_text, text)

    doc_id = await asyncio.to_thread(
        db.insert_document,
        user_id=db_user_id,
        telegram_file_id=document.file_id,
        original_filename=document.file_name or "document.pdf",
        document_type="UNKNOWN",
        raw_text=text,
        chunk_count=len(chunks),
    )

    if doc_id is None:
        logger.error("insert_document returned None — aborting document processing.")
        await message.reply_text(
            "Something went wrong saving your document. Please try again."
        )
        return

    if chunks:
        try:
            await asyncio.to_thread(
                vector_store.add_document_chunks,
                telegram_id=user.id,
                document_id=doc_id,
                chunks=chunks,
            )
        except Exception as e:
            logger.error(f"Vector store failed for doc {doc_id}: {e}")

    await context.bot.send_chat_action(
        chat_id=message.chat_id, action=ChatAction.TYPING
    )
    result = await run_document_pipeline(
        telegram_user_id=user.id,
        db_user_id=db_user_id,
        text=text,
    )

    # Store health record from extraction
    try:
        health_record = HealthRecord.model_validate(result.extraction)

        await asyncio.to_thread(
            db.update_document_type,
            document_id=doc_id,
            document_type=health_record.document_type.value,
        )
        await asyncio.to_thread(
            db.insert_health_record,
            user_id=db_user_id,
            document_id=doc_id,
            document_type=health_record.document_type.value,
            document_date=health_record.document_date,
            primary_diagnosis=health_record.primary_finding,
            summary_json=health_record.model_dump_json(exclude_none=True),
        )
    except Exception as e:
        logger.warning(f"Could not parse extraction JSON for doc {doc_id}: {e}")

    response_text = result.final or (
        "I've read through your document and saved it to your records. "
        "Feel free to ask me any questions about it.\n\n"
        "Please remember that this is for informational purposes only. "
        "For any medical decisions, speak with your healthcare provider."
    )

    await _reply_md(message, response_text)


async def handle_text_query(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle a free-text message from the user."""
    if not update.effective_user or not update.message or not update.message.text:
        return

    user = update.effective_user
    query = update.message.text.strip()

    if not query:
        return

    db_user_id = await asyncio.to_thread(
        db.upsert_user,
        telegram_id=user.id,
        first_name=user.first_name or "there",
        username=user.username,
    )

    await context.bot.send_chat_action(
        chat_id=update.message.chat_id, action=ChatAction.TYPING
    )

    result = await run_query_pipeline(
        telegram_user_id=user.id,
        db_user_id=db_user_id,
        query=query,
    )

    response_text = result.final or (
        "I don't have enough information in your records to answer that. "
        "If you share a relevant medical document, I'll be able to help.\n\n"
        "Please remember that this is for informational purposes only. "
        "For any medical decisions, speak with your healthcare provider."
    )

    await _reply_md(update.message, response_text)


async def handle_delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /delete — permanently erase all data for the requesting user."""
    if not update.effective_user or not update.message:
        return

    user = update.effective_user
    args = context.args or []

    if not args or args[0].lower() != "confirm":
        await update.message.reply_text(
            "This will permanently delete everything Guardia holds about you:\n"
            "- All uploaded documents and their extracted text\n"
            "- All health records and structured data\n"
            "- All stored embeddings used for search\n"
            "- Your active session history\n\n"
            "This cannot be undone.\n\n"
            "If you are sure, send: /delete confirm"
        )
        return

    try:
        await asyncio.to_thread(db.delete_user_data, user.id)
        await asyncio.to_thread(delete_user_collection, user.id)
        await delete_user_sessions(user.id)
    except Exception as e:
        logger.error(f"Failed to delete data for user {user.id}: {e}", exc_info=True)
        await update.message.reply_text(
            "Something went wrong while deleting your data. Please try again."
        )
        return

    await update.message.reply_text(
        "All your data has been permanently deleted from Guardia.\n\n"
        "If you ever want to start again, just send /start."
    )
