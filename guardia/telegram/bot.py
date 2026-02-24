"""
Telegram Application builder and handler registration.
"""

import logging

from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
)

from guardia.config import settings
from guardia.telegram.handlers import (
    handle_delete,
    handle_document,
    handle_help,
    handle_records,
    handle_start,
    handle_text_query,
)

logger = logging.getLogger(__name__)


def build_application() -> Application:
    """Build and return the configured Telegram Application."""
    app = Application.builder().token(settings.telegram_token).build()

    # Command handlers
    app.add_handler(CommandHandler("start", handle_start))
    app.add_handler(CommandHandler("help", handle_help))
    app.add_handler(CommandHandler("records", handle_records))
    app.add_handler(CommandHandler("delete", handle_delete))

    # Document handler (PDF uploads)
    app.add_handler(
        MessageHandler(filters.Document.PDF, handle_document)
    )

    # Text message handler (fallback for all non-command text)
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_query)
    )

    logger.info("Telegram application configured with all handlers.")
    return app
