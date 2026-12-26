"""
memory_optimizer.py
-------------------
Memory Optimization Service

Optimizes conversation memory before sending it
to the AI model. The optimizer removes redundant
information while preserving important context,
reducing token usage and improving prompt quality.
"""

import logging
from copy import deepcopy
from typing import Any, Dict, List, Optional

from services.conversation_memory import get_state

# ------------------------------------------------------------------
# Logging
# ------------------------------------------------------------------

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Maximum timeline events to retain
MAX_TIMELINE_EVENTS = 15


# ------------------------------------------------------------------
# Helper Functions
# ------------------------------------------------------------------

def _remove_duplicates(items: List[Any]) -> List[Any]:
    """
    Remove duplicate values while preserving order.
    """

    return list(dict.fromkeys(items))


def _compress_timeline(events: List[str]) -> List[str]:
    """
    Compress duplicate timeline events.

    Example:
        10:00 - Fire detected
        10:01 - Fire detected
        10:05 - Fire detected

    becomes

        10:00 - Fire detected (occurred 3 times)
    """

    if not events:
        return []

    counts = {}
    compressed = []

    # Count occurrences
    for event in events:
        text = event.split(" - ", 1)[-1]
        counts[text] = counts.get(text, 0) + 1

    # Keep first occurrence only
    seen = set()

    for event in events:
        text = event.split(" - ", 1)[-1]

        if text in seen:
            continue

        seen.add(text)

        if counts[text] > 1:
            compressed.append(
                f"{event} (occurred {counts[text]} times)"
            )
        else:
            compressed.append(event)

    return compressed[-MAX_TIMELINE_EVENTS:]


# ------------------------------------------------------------------
# Memory Optimizer
# ------------------------------------------------------------------

def compress_memory(session_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Compress conversation memory before sending
    it to the AI model.

    Returns:
        dict: Optimized memory.
    """

    memory = deepcopy(get_state(session_id))

    # --------------------------------------------------------------
    # Remove Duplicate Lists
    # --------------------------------------------------------------

    for field in ("hazards", "people", "pets"):
        if memory.get(field):
            memory[field] = _remove_duplicates(memory[field])

    # --------------------------------------------------------------
    # Compress Timeline
    # --------------------------------------------------------------

    memory["timeline"] = _compress_timeline(
        memory.get("timeline", [])
    )

    logger.info("Conversation memory optimized successfully.")

    return memory