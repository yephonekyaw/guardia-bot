"""
Guardia Bot — entry point.

Starts the Telegram bot with long-polling.
"""

import logging
import os

# Google AI Studio (not Vertex AI): route ADK model calls through AI Studio
os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "0")

from guardia.config import ensure_data_dirs, settings  # noqa: E402 (must come after env var)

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

    # Expose GOOGLE_API_KEY to ADK and google-generativeai
    os.environ.setdefault("GOOGLE_API_KEY", settings.google_api_key)

    from guardia.telegram.bot import build_application

    app = build_application()
    logger.info("Starting Guardia Bot (polling)…")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
