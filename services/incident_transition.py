"""
Incident Transition Manager

Responsible for determining whether the user has
started describing a completely new emergency.
"""
_transition_happened = False

from services.conversation_memory import (
    get_state,
    reset_state,
    update_state
)

# Keep this list synchronized with your DISASTER_TOPICS
DISASTER_TYPES = [
    "earthquake",
    "fire",
    "flood",
    "cyclone",
    "landslide",
    "heatwave",
    "lightning",
    "first aid"
]


def detect_disaster_type(text: str):
    """
    Detect the disaster mentioned in the user's message.
    """

    text = text.lower()

    aliases = {
        "earthquake": ["earthquake", "quake", "aftershock", "tremor"],
        "fire": ["fire", "smoke", "burn", "burning"],
        "flood": ["flood", "flooding"],
        "cyclone": ["cyclone", "storm", "hurricane", "tornado", "typhoon"],
        "landslide": ["landslide", "mudslide", "rockfall"],
        "heatwave": ["heatwave", "heat stroke"],
        "lightning": ["lightning", "thunderstorm"],
        "first aid": ["cpr", "bleeding", "fracture", "burn injury"]
    }

    for disaster, words in aliases.items():
        if any(word in text for word in words):
            return disaster

    return None


def handle_incident_transition(question: str):
    """
    Detect when the user starts describing
    a completely different emergency.
    """

    detected = detect_disaster_type(question)

    if detected is None:
        return

    memory = get_state()

    current = memory.get("disaster")

    # First incident
    if current is None:
        update_state(disaster=detected)
        return

    # Same incident
    if current == detected:
        return

    print("\n" + "=" * 60)
    print("🔄 NEW INCIDENT DETECTED")
    print(f"{current.upper()}  ➜  {detected.upper()}")
    print("=" * 60)

    global _transition_happened
    _transition_happened = True

    reset_state()

    update_state(disaster=detected)

def transition_happened():
    """
    Return whether a new incident transition occurred.
    """
    return _transition_happened


def clear_transition_flag():
    """
    Reset the transition flag after it has been consumed.
    """
    global _transition_happened
    _transition_happened = False