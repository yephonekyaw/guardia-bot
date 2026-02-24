"""
Guardia Bot — entry point.

Starts the Telegram bot with long-polling.
"""

import logging
import os

from guardia.config import ensure_data_dirs, settings

# Configure logging
logging.basicConfig(
    format="%(asctime)s | %(levelname)-8s | %(name)s — %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


def main() -> None:
    # Initialise runtime data directories and SQLite schema
    ensure_data_dirs()

    from guardia.db.sqlite import init_db

    init_db()
    logger.info("Database initialised.")

    # OPENAI_API_KEY is used by ADK/LiteLLM for orchestration and by openai for embeddings
    os.environ.setdefault("OPENAI_API_KEY", settings.openai_api_key)

    from guardia.telegram.bot import build_application

    app = build_application()
    logger.info("Starting Guardia Bot (polling)…")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
