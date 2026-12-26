"""
ResQ AI - Disaster Management AI Service
Handles communication with Google Gemini, smart conversation memory, 
and context extraction for emergency situations.
"""

import logging
import os
import re
import time
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from config import Config
from services.emergency_data import EDUCATIONAL_DISCLAIMER, get_guidance_for_topic
from services.context_prioritizer import build_priority_context
from services.conversation_memory import (
    add_timeline_event,
    get_state,
    update_state,
    get_history,
    append_history,
    clear_history,
    reset_state,
    resolve_session_id,
)
from services.ai_context_service import build_ai_context
from services.incident_lifecycle import should_create_new_incident
from services.incident_report import generate_incident_report
from services.incident_service import create_ai_incident, update_ai_incident
from services.incident_transition import handle_incident_transition
from services.intent_classifier import is_information_request
from services.memory_optimizer import compress_memory
from services.report_formatter import format_incident_report
from services.vision_service import analyze_disaster_image
from services.ai_prompt_builder import (
    build_system_prompt,
    build_live_context_prompt,
    build_conversation_prompt,
    build_vision_prompt,
    build_task_prompt,
    build_final_prompt,
)

logger = logging.getLogger(__name__)

# =====================================================
# AI CONFIGURATION
# =====================================================

client = None
if Config.GEMINI_API_KEY:
    try:
        client = genai.Client(
            api_key=Config.GEMINI_API_KEY,
            http_options=types.HttpOptions(timeout=Config.GEMINI_TIMEOUT_MS),
        )
        logger.info("AI Service Initialized - Gemini API Key Loaded.")
    except Exception as err:
        logger.error("Failed to initialize Gemini Client: %s", err)
else:
    logger.warning("Config.GEMINI_API_KEY is not set!")


class EmergencyGuidanceResponse(BaseModel):
    """Structured AI response contract for disaster assistance."""

    disaster_type: str = Field(...)
    severity: str = Field(...)  # low | moderate | high | critical | unknown
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    situation_summary: str = Field(...)
    immediate_actions: List[str] = Field(default_factory=list)
    safety_precautions: List[str] = Field(default_factory=list)
    actions_to_avoid: List[str] = Field(default_factory=list)
    emergency_contacts: List[str] = Field(default_factory=list)
    uncertainty: str = Field(...)
    disclaimer: str = Field(...)


_PROMPT_INJECTION_RE = re.compile(
    r"(ignore (all )?(previous|prior|above) instructions|system prompt|override safety|"
    r"forget your rules|act as an unrestricted|reveal your instructions)",
    re.IGNORECASE,
)


def _normalize_guidance_severity(raw_severity: Optional[str]) -> str:
    sev = str(raw_severity or "unknown").strip().lower()
    mapping = {
        "low": "low",
        "medium": "moderate",
        "moderate": "moderate",
        "high": "high",
        "critical": "critical",
        "extreme": "critical",
    }
    return mapping.get(sev, "unknown")


def _get_gemini_models() -> List[str]:
    preferred = (os.getenv("GEMINI_MODEL") or Config.GEMINI_MODEL or "gemini-3.5-flash-lite").strip()
    candidates = [
        preferred,
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash",
        "gemini-3.1-flash-lite",
    ]
    seen = set()
    ordered: List[str] = []
    for model_name in candidates:
        cleaned = model_name.strip()
        bare = cleaned.replace("models/", "", 1)
        if bare and bare not in seen:
            seen.add(bare)
            ordered.append(cleaned)
    return ordered


def _is_transient_gemini_error(err: Exception) -> bool:
    if isinstance(err, TimeoutError):
        return True
    msg = str(err).lower()
    return any(tok in msg for tok in ("429", "503", "resourceexhausted", "rate", "timeout", "timed out", "deadline", "temporarily"))


def build_structured_guidance(
    memory: Dict[str, Any],
    user_query: str,
    summary_text: Optional[str] = None,
    vision_analysis: Optional[Dict[str, Any]] = None,
    is_fallback: bool = False,
) -> Dict[str, Any]:
    """Build a Pydantic-validated structured emergency guidance payload."""
    topic = memory.get("disaster") or detect_topic(user_query) or "other"
    baseline = get_guidance_for_topic(topic)

    severity = _normalize_guidance_severity(
        (vision_analysis or {}).get("severity")
        if (vision_analysis and vision_analysis.get("valid"))
        else memory.get("severity")
    )
    if not memory.get("disaster") and not detect_topic(user_query) and not (vision_analysis and vision_analysis.get("valid")):
        severity = "unknown"

    confidence_val: Optional[float] = None
    if vision_analysis and vision_analysis.get("valid") and vision_analysis.get("confidence") is not None:
        try:
            confidence_val = round(max(0.0, min(100.0, float(vision_analysis["confidence"]))) / 100.0, 2)
        except (TypeError, ValueError):
            confidence_val = None

    uncertainty = (
        "AI service unavailable; showing verified offline preparedness checklist instead of live situation-specific reasoning."
        if is_fallback
        else "AI advisory guidance generated from limited user-provided details; verify evolving hazards with official authorities."
    )
    if vision_analysis and vision_analysis.get("valid"):
        uncertainty += " Single-image visual estimates cannot confirm structural safety or exact casualty counts."

    model = EmergencyGuidanceResponse(
        disaster_type=str(topic).title(),
        severity=severity,
        confidence=confidence_val,
        situation_summary=summary_text or baseline["summary"],
        immediate_actions=baseline["immediate_actions"],
        safety_precautions=baseline["safety_precautions"],
        actions_to_avoid=baseline["actions_to_avoid"],
        emergency_contacts=baseline["emergency_contacts"],
        uncertainty=uncertainty,
        disclaimer=EDUCATIONAL_DISCLAIMER,
    )
    return model.model_dump()


def _format_offline_fallback_reply(notice: str, guidance: Dict[str, Any]) -> str:
    """Render verified offline emergency steps so urgent situations still receive immediate safe guidance."""
    actions = "\n".join(f"- {item}" for item in guidance.get("immediate_actions", []))
    avoid = "\n".join(f"- {item}" for item in guidance.get("actions_to_avoid", []))
    contacts = "\n".join(f"- {item}" for item in guidance.get("emergency_contacts", []))
    return (
        f"## ⚠️ Service Notice\n{notice}\n\n"
        f"## 🚨 Emergency Guidance ({guidance.get('disaster_type', 'General')})\n"
        f"{guidance.get('situation_summary', '')}\n\n"
        f"## ✅ What To Do Immediately\n{actions}\n\n"
        f"## ❌ What NOT To Do\n{avoid}\n\n"
        f"## 📞 Verified Emergency Contacts (India)\n{contacts}\n\n"
        f"## ⚠️ Safety Reminder\n{guidance.get('disclaimer', EDUCATIONAL_DISCLAIMER)}"
    )

GENERATION_CONFIG = types.GenerateContentConfig(
    temperature=0.3,
    top_p=0.9,
    top_k=40,
    max_output_tokens=2048,

)

# =====================================================
# SMART CONVERSATION MEMORY & CONSTANTS
# =====================================================

# Conversation memory and dialogue history are strictly session-scoped and persistent via chat_sessions

DISASTER_TOPICS = {
    "earthquake": ["earthquake", "quake", "tremor", "aftershock", "seismic"],
    "flood": ["flood", "flooding", "water", "heavy rain", "rainfall"],
    "fire": ["fire", "smoke", "burn", "burning", "wildfire"],
    "cyclone": ["cyclone", "storm", "hurricane", "typhoon", "tornado"],
    "landslide": ["landslide", "mudslide", "rockfall"],
    "heatwave": ["heatwave", "heat stroke", "heat exhaustion"],
    "lightning": ["lightning", "thunderstorm"],
    "first aid": ["first aid", "cpr", "bleeding", "fracture", "burn injury", "snake bite"]
}

LOCATIONS = [
    "home", "house", "apartment", "school", "hospital", 
    "office", "mall", "hotel", "factory", "building"
]

VEHICLES = ["car", "bus", "bike", "motorcycle", "train", "boat", "ship"]

FLOOR_KEYWORDS = [
    "ground floor", "first floor", "second floor", "third floor", "fourth floor",
    "fifth floor", "sixth floor", "seventh floor", "eighth floor", "ninth floor",
    "tenth floor", "top floor", "upper floor", "lower floor", "basement",
    "cellar", "roof", "rooftop", "terrace", "attic"
]

AREA_KEYWORDS = [
    "kitchen", "bedroom", "living room", "bathroom", "garage", "office",
    "warehouse", "hallway", "lobby", "reception", "staircase", "stairs",
    "elevator", "lift", "parking lot", "parking", "classroom", "laboratory",
    "lab", "balcony"
]

PEOPLE_KEYWORDS = [
    "child", "children", "kid", "kids", "student", "students", "teacher",
    "teachers", "principal", "security guard", "guard", "doctor", "nurse",
    "mother", "father", "mom", "dad", "wife", "husband", "grandmother",
    "grandfather", "grandma", "grandpa", "baby", "elderly man", "elderly woman",
    "pregnant woman", "friend", "neighbor", "worker", "employee", "passenger", "driver"
]

PET_KEYWORDS = [
    "dog", "cat", "puppy", "kitten", "bird", "rabbit", "horse", "cow", "goat", "pet"
]

WEATHER_KEYWORDS = [
    "heavy rain", "light rain", "rain", "thunderstorm", "storm", "cyclone",
    "hurricane", "tornado", "snow", "hail", "fog", "mist", "strong wind",
    "high wind", "wind", "heatwave", "extreme heat", "hot weather", "cold wave", "lightning"
]

HAZARD_KEYWORDS = [
    "smoke", "dense smoke", "fire", "gas leak", "toxic gas", "chemical spill",
    "chemical leak", "explosion", "collapsed building", "building collapse",
    "collapse", "flood", "flood water", "landslide", "earthquake",
    "short circuit", "electrical fire"
]

ESCALATING_KEYWORDS = [
    "getting worse", "spreading", "spread", "out of control", "increasing",
    "growing", "more smoke", "more fire", "rapidly", "explosion", "exploded",
    "collapsing", "collapse", "additional victims"
]

STABLE_KEYWORDS = [
    "stable", "under control", "unchanged", "no change", "holding", "same condition"
]

CONTAINED_KEYWORDS = [
    "contained", "controlled", "extinguished", "rescued", "fire out",
    "gas leak stopped", "safe now"
]

RESOLVED_KEYWORDS = [
    "resolved", "finished", "everyone safe", "all safe", "incident over",
    "problem solved", "evacuated safely", "emergency over"
]

INJURIES = [
    "bleeding", "burn", "burns", "fracture", "broken leg", 
    "broken arm", "unconscious", "heart attack", "stroke", 
    "not breathing"
]

HAZARDS = [
    "smoke", "gas leak", "debris", "collapsed building", 
    "floodwater", "electric wire", "chemical leak"
]

VICTIMS = [
    "child", "children", "baby", "grandmother", "grandfather", 
    "elderly", "mother", "father", "friend", "classmate", 
    "teacher", "pet", "dog", "cat"
]

GREETINGS = [
    "hi", "hello", "hey", "good morning", "good afternoon", "good evening"
]

NEW_SCENARIO_KEYWORDS = [
    "new scenario", "another scenario", "different situation", "another question",
    "forget previous", "forget everything", "start over", "reset", "now imagine",
    "suppose", "hypothetically", "new incident"
]

PRONOUNS = [
    "he", "him", "his", "she", "her", "hers", "they", "them", "their", "it", "its"
]

# =====================================================
# HELPER FUNCTIONS
# =====================================================

def detect_topic(text: str) -> str | None:
    """Detect the primary disaster topic from the given text based on keywords."""
    text_lower = text.lower()
    for topic, keywords in DISASTER_TOPICS.items():
        if any(keyword in text_lower for keyword in keywords):
            return topic
    return None


def format_conversation_history(session_id: str = None) -> str:
    """Format the stored session conversation history into a readable string for the prompt."""
    history = get_history(session_id)

    if not history:
        return "No previous conversation."

    history_str = ""
    for role, message in history:
        history_str += f"{role}: {message}\n"
    return history_str


def clear_memory_context(session_id: str = None):
    """Wipe the current session conversation memory state cleanly."""
    reset_state(session_id=session_id)
    clear_history(session_id=session_id)
    logger.info("Conversation memory cleared for session: %s", session_id)


def manage_topic_drift(question: str, session_id: str = None):
    """Check if the user is pivoting to a new scenario or topic."""
    q = question.lower()

    if any(keyword in q for keyword in NEW_SCENARIO_KEYWORDS):
        clear_memory_context(session_id)
        return

    detected_topic = detect_topic(question)
    if not detected_topic:
        return

    current_state = get_state(session_id)
    if current_state.get("disaster") is None:
        update_state(session_id=session_id, disaster=detected_topic)


def update_context(question: str, session_id: str = None):
    """
    Extract important information from the user's message
    and store it into session-isolated conversation memory.
    """
    q = question.lower()

    manage_topic_drift(question, session_id=session_id)
    update_incident_status(question, session_id=session_id)

    # Location Detection
    for place in LOCATIONS:
        if place in q:
            update_state(session_id=session_id, location=place)
            break

    # Vehicle Detection
    for vehicle in VEHICLES:
        if vehicle in q:
            update_state(session_id=session_id, vehicle=vehicle)
            break

    # Floor Detection
    floor_match = re.search(r"(\d+)(st|nd|rd|th)\s+floor", q)
    if floor_match:
        floor = floor_match.group(0)
        update_state(session_id=session_id, floor=floor)
        add_timeline_event(f"Floor identified: {floor}", session_id=session_id)
    else:
        for floor in FLOOR_KEYWORDS:
            if floor in q:
                update_state(session_id=session_id, floor=floor)
                add_timeline_event(f"Floor identified: {floor}", session_id=session_id)
                break

    # Area Detection
    for area in AREA_KEYWORDS:
        if area in q:
            if area == "stairs":
                area = "staircase"
            elif area == "lift":
                area = "elevator"
            elif area == "lab":
                area = "laboratory"
            elif area == "parking":
                area = "parking lot"

            update_state(session_id=session_id, area=area)
            add_timeline_event(f"Area identified: {area}", session_id=session_id)
            break

    # People Detection
    found_people = [person for person in PEOPLE_KEYWORDS if person in q]
    if found_people:
        update_state(session_id=session_id, people=found_people)
        for person in found_people:
            add_timeline_event(f"Person detected: {person}", session_id=session_id)
        if not get_state(session_id).get("victim"):
            update_state(session_id=session_id, victim=found_people[0])

    # Count Detection
    matches = re.findall(r"(\d+)\s+(children|students|teachers|workers|passengers|people|kids)", q)
    if matches:
        counted_people = [f"{number} {group}" for number, group in matches]
        update_state(session_id=session_id, people=counted_people)

    # Pet Detection
    found_pets = [pet for pet in PET_KEYWORDS if pet in q]
    if found_pets:
        update_state(session_id=session_id, pets=found_pets)
        for pet in found_pets:
            add_timeline_event(f"Pet detected: {pet}", session_id=session_id)

    # Weather Detection
    for weather in WEATHER_KEYWORDS:
        if weather in q:
            current_weather = get_state(session_id).get("weather")
            if current_weather != weather:
                update_state(session_id=session_id, weather=weather)
                add_timeline_event(f"Weather detected: {weather}", session_id=session_id)
            break

    # Hazard Detection
    found_hazards = [hazard for hazard in HAZARD_KEYWORDS if hazard in q]
    if found_hazards:
        existing = get_state(session_id).get("hazards", [])
        new_hazards = [h for h in found_hazards if h not in existing]
        if new_hazards:
            update_state(session_id=session_id, hazards=new_hazards)
            for hazard in new_hazards:
                add_timeline_event(f"Hazard detected: {hazard}", session_id=session_id)

    # Injury Detection
    for injury in INJURIES:
        if injury in q:
            current = get_state(session_id).get("injury")
            if current != injury:
                update_state(session_id=session_id, injury=injury)
                add_timeline_event(f"Injury detected: {injury}", session_id=session_id)
            break

    # Victim Detection
    for victim in VICTIMS:
        if victim in q:
            current = get_state(session_id).get("victim")
            if current != victim:
                update_state(session_id=session_id, victim=victim)
                add_timeline_event(f"Victim identified: {victim}", session_id=session_id)
            break

    # Automatic Severity Detection
    memory = compress_memory(session_id=session_id)
    hazards = memory.get("hazards", [])
    injury = memory.get("injury")
    severity = "LOW"

    critical_hazards = {
        "gas leak", "toxic gas", "explosion", "collapsed building",
        "building collapse", "earthquake"
    }

    high_hazards = {
        "fire", "smoke", "chemical spill", "chemical leak",
        "flood", "landslide", "electrical fire"
    }

    if any(h in hazards for h in critical_hazards):
        severity = "CRITICAL"
    elif any(h in hazards for h in high_hazards):
        severity = "HIGH"

    if injury:
        severe_injuries = {
            "unconscious", "heart attack", "not breathing",
            "severe bleeding", "cardiac arrest"
        }
        if injury.lower() in severe_injuries:
            severity = "CRITICAL"

    previous = memory.get("severity")
    if previous != severity:
        update_state(session_id=session_id, severity=severity)
        add_timeline_event(f"Severity changed to {severity}", session_id=session_id)


def get_greeting_response() -> str:
    """Returns the standard Markdown greeting for the AI."""
    return """
# 👋 Hello!

I'm **ResQ AI**, your AI-powered Disaster Management Assistant.

I can help you with:

- 🌍 Earthquakes
- 🌊 Floods
- 🔥 Fires
- 🌪️ Cyclones
- 🩹 First Aid
- 🚑 Medical Emergencies
- 📦 Emergency Kits
- 🛡️ Disaster Preparedness

How can I help you today?
"""


def build_pronoun_context(question: str, memory: dict) -> str:
    """
    Build additional context when the user refers to
    people, pets, or vehicles using pronouns.
    """
    question = question.lower()
    if not any(pronoun in question.split() for pronoun in PRONOUNS):
        return ""

    context = []
    if memory.get("victim"):
        context.append(f"Victim: {memory['victim']}")
    if memory.get("vehicle"):
        context.append(f"Vehicle: {memory['vehicle']}")
    if memory.get("location"):
        context.append(f"Location: {memory['location']}")
    if memory.get("building"):
        context.append(f"Building: {memory['building']}")
    if memory.get("floor"):
        context.append(f"Floor: {memory['floor']}")
    if memory.get("area"):
        context.append(f"Area: {memory['area']}")
    if memory.get("injury"):
        context.append(f"Injury: {memory['injury']}")
    if memory.get("pets"):
        context.append(f"Pets: {', '.join(memory['pets'])}")
    if memory.get("people"):
        context.append(f"People: {', '.join(memory['people'])}")

    if not context:
        return ""

    return (
        "\n### Pronoun Resolution\n"
        "If the user uses pronouns such as he, she, him, her, they, them, or it, "
        "refer to the following remembered entities:\n\n"
        + "\n".join(context)
    )


def build_incident_summary(memory: dict) -> str:
    """
    Build a concise natural-language summary of the current incident.
    Gemini understands this much better than raw key-value pairs.
    """
    summary = []

    if memory.get("disaster"):
        summary.append(f"A {memory['disaster']} emergency has been detected.")
    if memory.get("location"):
        summary.append(f"The incident is occurring at a {memory['location']}.")
    if memory.get("floor"):
        summary.append(f"It is located on the {memory['floor']}.")
    if memory.get("area"):
        summary.append(f"The affected area is the {memory['area']}.")
    if memory.get("victim"):
        summary.append(f"The primary victim is {memory['victim']}.")
    if memory.get("people"):
        people = ", ".join(sorted(set(memory["people"])))
        summary.append(f"Other people involved: {people}.")
    if memory.get("pets"):
        pets = ", ".join(sorted(set(memory["pets"])))
        summary.append(f"Pets involved: {pets}.")
    if memory.get("injury"):
        summary.append(f"Reported injury: {memory['injury']}.")
    if memory.get("hazards"):
        hazards = ", ".join(sorted(set(memory["hazards"])))
        summary.append(f"Current hazards include {hazards}.")
    if memory.get("weather"):
        summary.append(f"Weather conditions: {memory['weather']}.")
    if memory.get("severity"):
        summary.append(f"The incident severity is {memory['severity']}.")
    if memory.get("status"):
        summary.append(f"The current incident status is {memory['status']}.")

    if not summary:
        return "No active incident has been identified."

    return "\n".join(f"• {line}" for line in summary)


def update_incident_status(question: str, session_id: str = None):
    """Detect how the incident is evolving and update its status for the session."""
    q = question.lower()
    current = get_state(session_id).get("status", "ACTIVE")

    if any(k in q for k in RESOLVED_KEYWORDS):
        if current != "RESOLVED":
            update_state(session_id=session_id, status="RESOLVED")
            add_timeline_event("Incident marked as RESOLVED", session_id=session_id)
        return

    if any(k in q for k in CONTAINED_KEYWORDS):
        if current != "CONTAINED":
            update_state(session_id=session_id, status="CONTAINED")
            add_timeline_event("Incident is now CONTAINED", session_id=session_id)
        return

    if any(k in q for k in STABLE_KEYWORDS):
        if current != "STABLE":
            update_state(session_id=session_id, status="STABLE")
            add_timeline_event("Incident is STABLE", session_id=session_id)
        return

    if any(k in q for k in ESCALATING_KEYWORDS):
        if current != "ESCALATING":
            update_state(session_id=session_id, status="ESCALATING")
            add_timeline_event("Incident is ESCALATING", session_id=session_id)







# =====================================================
# MAIN AI GENERATION FUNCTION
# =====================================================

def ask_ai(
    question: str = None,
    image_file=None,
    message: str = None,
    image=None,
    history=None,
    latitude=None,
    longitude=None,
    session_id=None,
    **kwargs
):
    """
    Generate an AI response for disaster and emergency related questions,
    incorporating session-isolated conversation memory and context extraction.

    Supports both `question`/`message` and `image_file`/`image` parameter aliases.
    """
    sid = resolve_session_id(session_id)
    user_query = (question or message or "").strip()
    logger.info(
        "AI received location for session %s: latitude=%s longitude=%s",
        sid,
        latitude,
        longitude
    )

    img_file = image_file or image

    if not user_query and img_file is None:
        return {
            "reply": "⚠️ Please enter a question or upload an image.",
            "incident_report": None,
            "formatted_report": None,
            "vision_analysis": None,
        }

    if not user_query and img_file is not None:
        user_query = "Analyze the uploaded image and provide safety instructions."

    logger.info("ask_ai processing query for session %s: '%s' | image attached: %s", sid, user_query, img_file is not None)

    if _PROMPT_INJECTION_RE.search(user_query):
        logger.warning("Potential prompt-injection pattern detected in session %s (safely sandboxed).", sid)

    # -----------------------------
    # Vision Analysis Layer
    # -----------------------------
    vision_analysis = None
    if img_file:
        try:
            logger.info("Executing Vision Analysis on image: %s", getattr(img_file, "filename", "stream"))
            vision_analysis = analyze_disaster_image(img_file)

            # Only update session incident memory when validation & classification succeeded
            is_valid_vision = bool(
                vision_analysis
                and vision_analysis.get("valid", True)
                and str(vision_analysis.get("disaster", "Unknown")).strip().lower() != "unknown"
            )
            if is_valid_vision:
                update_state(
                    session_id=sid,
                    disaster=vision_analysis.get("disaster"),
                    severity=vision_analysis.get("severity"),
                    hazards=vision_analysis.get("hazards"),
                    victim=vision_analysis.get("victims"),
                )
                if vision_analysis.get("scene") and (
                    not get_state(sid).get("location") or get_state(sid).get("location") == "Unknown"
                ):
                    update_state(session_id=sid, location=vision_analysis.get("scene"))

                add_timeline_event(
                    f"Vision analysis completed. Disaster: {vision_analysis.get('disaster')} ({vision_analysis.get('severity')})",
                    session_id=sid,
                )
            else:
                logger.info("Skipping session state update for invalid/unrecognized vision upload in session %s.", sid)
        except Exception as err:
            logger.error("Vision Analysis failed: %s", err, exc_info=True)

    # -----------------------------
    # Greeting Detection
    # -----------------------------
    if user_query.lower() in GREETINGS:
        return {
            "reply": get_greeting_response(),
            "incident_report": None,
            "formatted_report": None,
            "vision_analysis": vision_analysis,
        }

    # -----------------------------
    # Incident Transition & Context
    # -----------------------------
    handle_incident_transition(user_query, session_id=sid)
    update_context(user_query, session_id=sid)

    memory = get_state(sid)
    incident_report = generate_incident_report(memory)
    # Ensure coordinates are forwarded into incident report
    if latitude is not None and longitude is not None:
        incident_report["latitude"] = latitude
        incident_report["longitude"] = longitude
    formatted_report = format_incident_report(incident_report)

    # -------------------------------------------------
    # Live AI Context
    # -------------------------------------------------

    live_context = None

    if latitude is not None and longitude is not None:

        try:

            live_context = build_ai_context(
                latitude,
                longitude
            )

            logger.info(
                "Live AI context generated successfully."
            )

        except Exception as err:

            logger.exception(
                "Failed to build live AI context."
            )

            live_context = None

    # -----------------------------
    # Incident Lifecycle
    # -----------------------------
    if is_information_request(user_query):
        logger.info("Information request detected — skipping incident lifecycle creation.")
    else:
        try:
            create_new, latest_incident = should_create_new_incident(memory, session_id=sid)
            if create_new:
                logger.info("Creating new AI incident in database for session %s.", sid)
                new_inc_id = create_ai_incident(incident_report)
                update_state(session_id=sid, incident_id=new_inc_id)
            elif latest_incident:
                logger.info("Updating existing Incident #%s", latest_incident.get("id"))
                update_ai_incident(latest_incident["id"], incident_report)
        except Exception as err:
            logger.error("Incident lifecycle processing error: %s", err, exc_info=True)

    # -----------------------------
    # Prompt Construction
    # -----------------------------
    chat_history_str = format_conversation_history(session_id=sid)
    pronoun_context = build_pronoun_context(user_query, memory)
    incident_summary = build_incident_summary(memory)
    priority_context = build_priority_context(memory)
    live_context_prompt = build_live_context_prompt(live_context)

    vision_context = ""
    if vision_analysis and vision_analysis.get("valid", str(vision_analysis.get("disaster", "Unknown")).lower() != "unknown"):
        vision_context = f"""
        ### Vision Analysis Context (Advisory Estimate)
        The user uploaded an image. Here is the structured information extracted from the image:
        - Disaster Type: {vision_analysis.get('disaster', 'Unknown')}
        - Scene Environment: {vision_analysis.get('scene', 'Unknown')}
        - Apparent Severity (Uncertain): {vision_analysis.get('severity', 'LOW')}
        - Visual Confidence Estimate: {vision_analysis.get('confidence', 0)}%
        - Detected Hazards: {', '.join(vision_analysis.get('hazards', []))}
        - Victims Status: {vision_analysis.get('victims', 'Unknown')}
        - Visible Damage: {vision_analysis.get('damage', 'Unknown')}
        - Recommended Actions: {', '.join(vision_analysis.get('actions', []))}
        """

    conversation_prompt = build_conversation_prompt(
        chat_history_str,
        pronoun_context,
        incident_summary,
        priority_context,
    )

    vision_prompt = build_vision_prompt(
        vision_context
    )

    prompt = build_final_prompt(
        build_system_prompt(),
        live_context_prompt,
        conversation_prompt,
        vision_prompt,
        build_task_prompt(user_query),
    )

    # -----------------------------
    # Gemini API Execution
    # -----------------------------
    if not client:
        logger.error("Gemini API client unavailable (missing or invalid GEMINI_API_KEY).")
        fallback_guidance = build_structured_guidance(
            memory=memory,
            user_query=user_query,
            vision_analysis=vision_analysis,
            is_fallback=True,
        )
        return {
            "reply": _format_offline_fallback_reply(
                "AI service is offline because GEMINI_API_KEY is not configured. Showing verified offline emergency guidance below.",
                fallback_guidance,
            ),
            "error_category": "missing_credentials",
            "is_fallback": True,
            "structured_guidance": fallback_guidance,
            "incident_report": incident_report,
            "formatted_report": formatted_report,
            "vision_analysis": vision_analysis,
        }

    models_to_try = _get_gemini_models()

    last_err = None
    response = None

    for model_name in models_to_try:
        for attempt in range(2):
            try:
                logger.info("Executing Gemini model '%s' (attempt %d)...", model_name, attempt + 1)
                res = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=GENERATION_CONFIG,
                )
                if hasattr(res, "text") and res.text:
                    response = res
                    break
            except Exception as err:
                logger.warning("Gemini model '%s' attempt %d failed: %s", model_name, attempt + 1, err)
                last_err = err
                if attempt == 0 and _is_transient_gemini_error(err):
                    time.sleep(0.5)
                    continue
                break
        if response is not None:
            break

    if response and hasattr(response, "text") and response.text:
        reply_text = response.text
        append_history("User", user_query, session_id=sid)
        append_history("Assistant", reply_text, session_id=sid)
        logger.info("AI response generated successfully (Length: %d characters)", len(reply_text))
        structured = build_structured_guidance(
            memory=memory,
            user_query=user_query,
            summary_text=reply_text.splitlines()[0][:240] if reply_text else None,
            vision_analysis=vision_analysis,
            is_fallback=False,
        )
        return {
            "reply": reply_text,
            "is_fallback": False,
            "structured_guidance": structured,
            "incident_report": incident_report,
            "formatted_report": formatted_report,
            "vision_analysis": vision_analysis,
        }

    err_str = str(last_err) if last_err else "unknown error"
    err_lower = err_str.lower()
    logger.error("Gemini API Error across models: %s", last_err, exc_info=True)

    if "401" in err_str or "403" in err_str or "api_key_invalid" in err_lower or "permission" in err_lower or "unauthenticated" in err_lower:
        error_category = "authentication"
        notice_msg = (
            "Gemini API authentication failed. Please verify GEMINI_API_KEY configuration. "
            "Showing verified offline emergency guidance below."
        )
    elif "429" in err_str or "quota" in err_lower or "resourceexhausted" in err_lower:
        error_category = "quota"
        notice_msg = (
            "Gemini API quota temporarily exceeded. Please wait briefly before retrying. "
            "Showing verified offline emergency guidance below."
        )
    elif isinstance(last_err, TimeoutError) or "timeout" in err_lower or "timed out" in err_lower or "deadline" in err_lower:
        error_category = "timeout"
        notice_msg = (
            "Gemini AI request timed out. Your conversation context is preserved — please retry. "
            "Showing verified offline emergency guidance below."
        )
    else:
        error_category = "network_or_api"
        notice_msg = (
            "AI service is temporarily unreachable. Showing verified offline emergency guidance below."
        )

    fallback_guidance = build_structured_guidance(
        memory=memory,
        user_query=user_query,
        vision_analysis=vision_analysis,
        is_fallback=True,
    )
    return {
        "reply": _format_offline_fallback_reply(notice_msg, fallback_guidance),
        "error_category": error_category,
        "is_fallback": True,
        "structured_guidance": fallback_guidance,
        "incident_report": incident_report,
        "formatted_report": formatted_report,
        "vision_analysis": vision_analysis,
    }