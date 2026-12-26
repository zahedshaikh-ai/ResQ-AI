"""
intent_classifier.py
--------------------
Intent Classification Service

Determines whether a user's message is:

    • INCIDENT REPORT
    • INFORMATION REQUEST

This lightweight classifier is rule-based and is used
before invoking the AI model.
"""

import logging
import re
from typing import Final

# ------------------------------------------------------------------
# Logging
# ------------------------------------------------------------------

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ------------------------------------------------------------------
# Constants
# ------------------------------------------------------------------

QUESTION_WORDS: Final[set[str]] = {
    "how",
    "what",
    "why",
    "when",
    "where",
    "who",
    "which",
    "whose",
    "whom",
    "can",
    "could",
    "should",
    "would",
    "will",
    "is",
    "are",
    "am",
    "was",
    "were",
    "do",
    "does",
    "did",
    "may",
    "might",
}

WORD_PATTERN = re.compile(r"\w+")


# ------------------------------------------------------------------
# Intent Detection
# ------------------------------------------------------------------

def is_information_request(message: str) -> bool:
    """
    Determine whether the user is asking a question.

    Rules:
        1. Contains a question mark.
        2. Starts with a question word.

    Args:
        message: User input.

    Returns:
        bool:
            True  -> Information request
            False -> Likely incident report
    """

    if not message:
        return False

    text = message.strip().lower()

    # --------------------------------------------------------------
    # Rule 1: Question Mark
    # --------------------------------------------------------------

    if "?" in text:
        logger.debug("Detected information request (question mark).")
        return True

    # --------------------------------------------------------------
    # Rule 2: Starts with Question Word
    # --------------------------------------------------------------

    words = WORD_PATTERN.findall(text)

    if words and words[0] in QUESTION_WORDS:
        logger.debug(
            "Detected information request (question word: %s).",
            words[0],
        )
        return True

    return False