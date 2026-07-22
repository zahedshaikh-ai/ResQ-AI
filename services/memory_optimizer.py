"""
Memory Optimizer
Compresses conversation memory before sending it to Gemini.
"""

from services.conversation_memory import get_state
from copy import deepcopy

def compress_memory():
    memory = deepcopy(get_state())

    # --------------------------
    # Remove duplicate hazards
    # --------------------------

    if memory.get("hazards"):
        memory["hazards"] = list(dict.fromkeys(memory["hazards"]))

    # --------------------------
    # Remove duplicate people
    # --------------------------

    if memory.get("people"):
        memory["people"] = list(dict.fromkeys(memory["people"]))

    # --------------------------
    # Remove duplicate pets
    # --------------------------

    if memory.get("pets"):
        memory["pets"] = list(dict.fromkeys(memory["pets"]))

    # --------------------------
    # Compress Timeline
    # --------------------------

    timeline = memory.get("timeline", [])

    compressed = []
    counts = {}

    # Count duplicate events
    for event in timeline:
        text = event.split(" - ", 1)[-1]
        counts[text] = counts.get(text, 0) + 1

    # Keep only one copy of each event
    for event in timeline:
        text = event.split(" - ", 1)[-1]

        if counts[text] == 1:
            compressed.append(event)

        elif counts[text] > 1:

            if not any(text in e for e in compressed):
                compressed.append(
                    event + f" (occurred {counts[text]} times)"
                )

    # Keep latest 15 events
    memory["timeline"] = compressed[-15:]

    return memory