"""
Intent Classifier

Determines whether the user's message is:

- INCIDENT
- INFORMATION
"""

import re


QUESTION_WORDS = {
    "how",
    "what",
    "why",
    "when",
    "where",
    "who",
    "can",
    "could",
    "should",
    "is",
    "are",
    "do",
    "does",
    "did"
}


def is_information_request(message: str) -> bool:
    """
    Returns True if the message is asking for information
    rather than reporting an incident.
    """

    text = message.strip().lower()

    if "?" in text:
        return True

    first_word = re.findall(r"\w+", text)

    if first_word and first_word[0] in QUESTION_WORDS:
        return True

    return False