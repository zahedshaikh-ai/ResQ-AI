# services/conversation_memory.py

conversation_state = {
    "disaster": None,
    "location": None,
    "building": None,
    "floor": None,
    "area": None,
    "vehicle": None,
    "weather": None,
    "severity": "LOW",
    "status": "ACTIVE",
    "victim": None,
    "injury": None,
    "people": [],
    "pets": [],
    "hazards": [],
    "timeline": [],
    "emergency": False,
}


def get_state():
    return conversation_state


def reset_state():
    """
    Reset the entire conversation memory.
    """
    global conversation_state

    conversation_state = {
    "disaster": None,
    "location": None,
    "building": None,
    "floor": None,
    "area": None,
    "vehicle": None,
    "weather": None,
    "severity": "LOW",
    "status": "ACTIVE",
    "victim": None,
    "injury": None,
    "people": [],
    "pets": [],
    "hazards": [],
    "timeline": [],
    "emergency": False,
}


def update_state(**kwargs):

    global conversation_state

    for key, value in kwargs.items():

        if value is None:
            continue

        # Handle list fields
        if key in ["people", "pets", "hazards"]:

            if not isinstance(value, list):
                value = [value]

            existing = conversation_state.get(key, [])

            for item in value:

                item = str(item).strip().lower()

                if item and item not in existing:
                    existing.append(item)

            conversation_state[key] = existing

        # Handle normal fields
        else:
            conversation_state[key] = value

from datetime import datetime


def add_timeline_event(event):

    global conversation_state

    timestamp = datetime.now().strftime("%H:%M")

    entry = f"{timestamp} - {event}"

    timeline = conversation_state.get("timeline", [])

    # Avoid duplicate consecutive events
    if timeline and timeline[-1] == entry:
        return

    timeline.append(entry)

    # Keep only the latest 20 events
    conversation_state["timeline"] = timeline[-20:]

def clear_field(field):
    """
    Clear a single field from memory.
    """

    if field not in conversation_state:
        return

    if field == "status":
        conversation_state[field] = "ACTIVE"

    elif field == "severity":
        conversation_state[field] = "LOW"

    elif isinstance(conversation_state[field], list):
        conversation_state[field].clear()

    elif isinstance(conversation_state[field], bool):
        conversation_state[field] = False

    else:
        conversation_state[field] = None


def is_emergency():
    """
    Returns True if the current conversation is marked as an emergency.
    """

    return conversation_state["emergency"]