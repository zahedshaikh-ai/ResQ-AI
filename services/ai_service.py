"""
ResQ AI - Disaster Management AI Service
Handles communication with Google Gemini, smart conversation memory, 
and context extraction for emergency situations.
"""

import re
import traceback
import threading
from collections import deque
from datetime import datetime
from google import genai
from google.genai import types
from config import Config
from services.conversation_memory import get_state, add_timeline_event, clear_field, reset_state, update_state
from services.memory_optimizer import compress_memory
from services.context_prioritizer import build_priority_context
from services.image_processor import validate_image, image_to_gemini
from services.vision_service import analyze_disaster_image
from services.incident_report import generate_incident_report
from services.report_formatter import format_incident_report
from services.incident_service import create_ai_incident
from services.incident_lifecycle import should_create_new_incident
from services.incident_transition import handle_incident_transition
from services.intent_classifier import is_information_request
from services.incident_service import (
    create_ai_incident,
    update_ai_incident
)

print("AI SERVICE LOADED")

# =====================================================
# AI CONFIGURATION
# =====================================================

client = genai.Client(api_key=Config.GEMINI_API_KEY)
print("=" * 60)
print("AI SERVICE INITIALIZED")
print("Gemini API Key Loaded:", bool(Config.GEMINI_API_KEY))
print("=" * 60)

GENERATION_CONFIG = types.GenerateContentConfig(
    temperature=0.3,
    top_p=0.9,
    top_k=40,
    max_output_tokens=600,
)

# =====================================================
# SMART CONVERSATION MEMORY & CONSTANTS
# =====================================================

# Store the last 8 messages for context
conversation_history = deque(maxlen=20)

# Grouped keywords for cleaner topic detection and extraction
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
    "ground floor",
    "first floor",
    "second floor",
    "third floor",
    "fourth floor",
    "fifth floor",
    "sixth floor",
    "seventh floor",
    "eighth floor",
    "ninth floor",
    "tenth floor",
    "top floor",
    "upper floor",
    "lower floor",
    "basement",
    "cellar",
    "roof",
    "rooftop",
    "terrace",
    "attic"
]

AREA_KEYWORDS = [
    "kitchen",
    "bedroom",
    "living room",
    "bathroom",
    "garage",
    "office",
    "warehouse",
    "hallway",
    "lobby",
    "reception",
    "staircase",
    "stairs",
    "elevator",
    "lift",
    "parking lot",
    "parking",
    "classroom",
    "laboratory",
    "lab",
    "balcony"
]

PEOPLE_KEYWORDS = [

    "child",
    "children",
    "kid",
    "kids",

    "student",
    "students",

    "teacher",
    "teachers",

    "principal",

    "security guard",
    "guard",

    "doctor",
    "nurse",

    "mother",
    "father",

    "mom",
    "dad",

    "wife",
    "husband",

    "grandmother",
    "grandfather",

    "grandma",
    "grandpa",

    "baby",

    "elderly man",
    "elderly woman",

    "pregnant woman",

    "friend",

    "neighbor",

    "worker",

    "employee",

    "passenger",

    "driver"
]

PET_KEYWORDS = [

    "dog",
    "cat",

    "puppy",
    "kitten",

    "bird",

    "rabbit",

    "horse",

    "cow",

    "goat",

    "pet"
]

WEATHER_KEYWORDS = [
    "heavy rain",
    "light rain",
    "rain",
    "thunderstorm",
    "storm",
    "cyclone",
    "hurricane",
    "tornado",
    "snow",
    "hail",
    "fog",
    "mist",
    "strong wind",
    "high wind",
    "wind",
    "heatwave",
    "extreme heat",
    "hot weather",
    "cold wave",
    "lightning"
]

HAZARD_KEYWORDS = [
    "smoke",
    "dense smoke",
    "fire",
    "gas leak",
    "toxic gas",
    "chemical spill",
    "chemical leak",
    "explosion",
    "collapsed building",
    "building collapse",
    "collapse",
    "flood",
    "flood water",
    "landslide",
    "earthquake",
    "short circuit",
    "electrical fire"
]

ESCALATING_KEYWORDS = [
    "getting worse",
    "spreading",
    "spread",
    "out of control",
    "increasing",
    "growing",
    "more smoke",
    "more fire",
    "rapidly",
    "explosion",
    "exploded",
    "collapsing",
    "collapse",
    "additional victims"
]

STABLE_KEYWORDS = [
    "stable",
    "under control",
    "unchanged",
    "no change",
    "holding",
    "same condition"
]

CONTAINED_KEYWORDS = [
    "contained",
    "controlled",
    "extinguished",
    "rescued",
    "fire out",
    "gas leak stopped",
    "safe now"
]

RESOLVED_KEYWORDS = [
    "resolved",
    "finished",
    "everyone safe",
    "all safe",
    "incident over",
    "problem solved",
    "evacuated safely",
    "emergency over"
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
    "hi",
    "hello",
    "hey",
    "good morning",
    "good afternoon",
    "good evening"
]

NEW_SCENARIO_KEYWORDS = [
    "new scenario",
    "another scenario",
    "different situation",
    "another question",
    "forget previous",
    "forget everything",
    "start over",
    "reset",
    "now imagine",
    "suppose",
    "hypothetically",
    "new incident"
]

PRONOUNS = [
    "he",
    "him",
    "his",
    "she",
    "her",
    "hers",
    "they",
    "them",
    "their",
    "it",
    "its"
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


def format_conversation_history() -> str:
    """Format the stored conversation history into a readable string for the prompt."""
    if not conversation_history:
        return "No previous conversation."
    
    history_str = ""
    for role, message in conversation_history:
        history_str += f"{role}: {message}\n"
    return history_str


def clear_memory_context():
    """Wipe the current conversation memory state when topics drift."""
    update_state(
        disaster=None,
        location=None,
        building=None,
        floor=None,
        area=None,
        vehicle=None,
        weather=None,
        victim=None,
        injury=None,
        severity="LOW",
        status="ACTIVE",
        people=[],
        pets=[],
        hazards=[],
        emergency=False
    )
    conversation_history.clear()
    print("[SYSTEM] Conversation memory cleared due to topic change.")


def manage_topic_drift(question: str):

    q = question.lower()

    # ----------------------------------------
    # User explicitly wants a new scenario
    # ----------------------------------------

    if any(keyword in q for keyword in NEW_SCENARIO_KEYWORDS):

        clear_memory_context()

        return

    # ----------------------------------------
    # Otherwise DO NOT clear memory
    # ----------------------------------------

    detected_topic = detect_topic(question)

    if not detected_topic:
        return

    current_state = get_state()

    if current_state["disaster"] is None:

        update_state(disaster=detected_topic)


def update_context(question: str):
    """
    Extract important information from the user's message
    and store it into conversation memory.
    """

    q = question.lower()

    # ----------------------------------
    # Topic Management
    # ----------------------------------

    manage_topic_drift(question)
    update_incident_status(question)

    # ----------------------------------
    # Location Detection
    # ----------------------------------

    for place in LOCATIONS:
        if place in q:
            update_state(location=place)
            break

    # ----------------------------------
    # Vehicle Detection
    # ----------------------------------

    for vehicle in VEHICLES:
        if vehicle in q:
            update_state(vehicle=vehicle)
            break

    # ----------------------------------
    # Floor Detection
    # ----------------------------------

    floor_match = re.search(
        r"(\d+)(st|nd|rd|th)\s+floor",
        q
    )

    if floor_match:

        floor = floor_match.group(0)

        update_state(floor=floor)

        add_timeline_event(f"Floor identified: {floor}")

    else:

        for floor in FLOOR_KEYWORDS:

            if floor in q:

                update_state(floor=floor)

                add_timeline_event(f"Floor identified: {floor}")

                break

    # ----------------------------------
    # Area Detection
    # ----------------------------------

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

            update_state(area=area)

            add_timeline_event(f"Area identified: {area}")

            break

    # ----------------------------------
    # People Detection
    # ----------------------------------

    found_people = []

    for person in PEOPLE_KEYWORDS:

        if person in q:

            found_people.append(person)

    if found_people:

        update_state(people=found_people)

        for person in found_people:
            add_timeline_event(f"Person detected: {person}")

        if not get_state().get("victim"):
            update_state(victim=found_people[0])

    # ----------------------------------
    # Count Detection
    # ----------------------------------

    matches = re.findall(
        r"(\d+)\s+(children|students|teachers|workers|passengers|people|kids)",
        q
    )

    if matches:

        counted_people = []

        for number, group in matches:
            counted_people.append(f"{number} {group}")

        update_state(people=counted_people)

    # ----------------------------------
    # Pet Detection
    # ----------------------------------

    found_pets = []

    for pet in PET_KEYWORDS:

        if pet in q:

            found_pets.append(pet)

    if found_pets:

        update_state(pets=found_pets)

        for pet in found_pets:
            add_timeline_event(f"Pet detected: {pet}")

    # ----------------------------------
    # Weather Detection
    # ----------------------------------

    for weather in WEATHER_KEYWORDS:

        if weather in q:

            current_weather = get_state().get("weather")

            if current_weather != weather:

                update_state(weather=weather)

                add_timeline_event(f"Weather detected: {weather}")

            break

    # ----------------------------------
    # Hazard Detection
    # ----------------------------------

    found_hazards = []

    for hazard in HAZARD_KEYWORDS:

        if hazard in q:

            found_hazards.append(hazard)

    if found_hazards:

        existing = get_state().get("hazards", [])

        new_hazards = [h for h in found_hazards if h not in existing]

        if new_hazards:

            update_state(hazards=new_hazards)

            for hazard in new_hazards:
                add_timeline_event(f"Hazard detected: {hazard}")

    # ----------------------------------
    # Injury Detection
    # ----------------------------------

    for injury in INJURIES:

        if injury in q:

            current = get_state().get("injury")

            if current != injury:

                update_state(injury=injury)

                add_timeline_event(f"Injury detected: {injury}")

            break

    # ----------------------------------
    # Victim Detection
    # ----------------------------------

    for victim in VICTIMS:

        if victim in q:

            current = get_state().get("victim")

            if current != victim:

                update_state(victim=victim)

                add_timeline_event(f"Victim identified: {victim}")

            break

    # ----------------------------------
    # Automatic Severity Detection
    # ----------------------------------

    memory = compress_memory()

    hazards = memory.get("hazards", [])

    injury = memory.get("injury")

    severity = "LOW"

    critical_hazards = {
        "gas leak",
        "toxic gas",
        "explosion",
        "collapsed building",
        "building collapse",
        "earthquake"
    }

    high_hazards = {
        "fire",
        "smoke",
        "chemical spill",
        "chemical leak",
        "flood",
        "landslide",
        "electrical fire"
    }

    if any(h in hazards for h in critical_hazards):

        severity = "CRITICAL"

    elif any(h in hazards for h in high_hazards):

        severity = "HIGH"

    if injury:

        severe_injuries = {
            "unconscious",
            "heart attack",
            "not breathing",
            "severe bleeding",
            "cardiac arrest"
        }

        if injury.lower() in severe_injuries:

            severity = "CRITICAL"

    previous = memory.get("severity")

    if previous != severity:

        update_state(severity=severity)

        add_timeline_event(f"Severity changed to {severity}")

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

    # Disaster
    if memory.get("disaster"):
        summary.append(
            f"A {memory['disaster']} emergency has been detected."
        )

    # Location
    if memory.get("location"):
        summary.append(
            f"The incident is occurring at a {memory['location']}."
        )

    # Floor
    if memory.get("floor"):
        summary.append(
            f"It is located on the {memory['floor']}."
        )

    # Area
    if memory.get("area"):
        summary.append(
            f"The affected area is the {memory['area']}."
        )

    # Victim
    if memory.get("victim"):
        summary.append(
            f"The primary victim is {memory['victim']}."
        )

    # People
    if memory.get("people"):
        people = ", ".join(sorted(set(memory["people"])))
        summary.append(
            f"Other people involved: {people}."
        )

    # Pets
    if memory.get("pets"):
        pets = ", ".join(sorted(set(memory["pets"])))
        summary.append(
            f"Pets involved: {pets}."
        )

    # Injury
    if memory.get("injury"):
        summary.append(
            f"Reported injury: {memory['injury']}."
        )

    # Hazards
    if memory.get("hazards"):
        hazards = ", ".join(sorted(set(memory["hazards"])))
        summary.append(
            f"Current hazards include {hazards}."
        )

    # Weather
    if memory.get("weather"):
        summary.append(
            f"Weather conditions: {memory['weather']}."
        )

    # Severity
    if memory.get("severity"):
        summary.append(
            f"The incident severity is {memory['severity']}."
        )

    # Status
    if memory.get("status"):
        summary.append(
            f"The current incident status is {memory['status']}."
        )

    if not summary:
        return "No active incident has been identified."

    return "\n".join(f"• {line}" for line in summary)

def update_incident_status(question: str):
    """
    Detect how the incident is evolving and update its status.
    """

    q = question.lower()

    current = get_state().get("status", "ACTIVE")

    if any(k in q for k in RESOLVED_KEYWORDS):

        if current != "RESOLVED":
            update_state(status="RESOLVED")
            add_timeline_event("Incident marked as RESOLVED")

        return

    if any(k in q for k in CONTAINED_KEYWORDS):

        if current != "CONTAINED":
            update_state(status="CONTAINED")
            add_timeline_event("Incident is now CONTAINED")

        return

    if any(k in q for k in STABLE_KEYWORDS):

        if current != "STABLE":
            update_state(status="STABLE")
            add_timeline_event("Incident is STABLE")

        return

    if any(k in q for k in ESCALATING_KEYWORDS):

        if current != "ESCALATING":
            update_state(status="ESCALATING")
            add_timeline_event("Incident is ESCALATING")

# =====================================================
# MAIN AI GENERATION FUNCTION
# =====================================================

def ask_ai(question: str, image_file=None):
    """
    Generate an AI response for disaster and emergency related questions,
    incorporating smart conversation memory and context extraction.
    """
    print("\n========== ENTER ask_ai() ==========")
    print("Question:", question)

    # -----------------------------
    # Input Validation
    # -----------------------------
    print("A. Input validated")
    if not question and image_file is None:
        return {
            "reply": "⚠️ Please enter a question or upload an image.",
            "incident_report": None,
            "formatted_report": None,
            "vision_analysis": None,
        }


    # Handle image upload with empty question
    if not question and image_file is not None:
        question = "Analyze the uploaded image and provide safety instructions."

    question = question.strip()
    print("=" * 60)
    print("ENTERED ask_ai()")
    print("QUESTION:", question)
    print("=" * 60)

    # -----------------------------
    # Vision Analysis Layer First
    # -----------------------------
    print("B. Before Vision Analysis")
    vision_analysis = None
    if image_file:
        print("=" * 60)
        print("🖼 IMAGE RECEIVED FOR VISION ANALYSIS FIRST")
        print("Filename:", image_file.filename)
        
        # Call independent Vision Analysis module
        vision_analysis = analyze_disaster_image(image_file)
        
        print("VISION ANALYSIS RESULT:")
        print(vision_analysis)
        print("=" * 60)
        
        # Update the conversation memory state with vision analysis findings
        update_state(
            disaster=vision_analysis.get("disaster"),
            severity=vision_analysis.get("severity"),
            hazards=vision_analysis.get("hazards"),
            victim=vision_analysis.get("victims"),
        )
        # Map scene to location if not set yet
        if vision_analysis.get("scene") and (not get_state().get("location") or get_state().get("location") == "Unknown"):
            update_state(location=vision_analysis.get("scene"))
            
        add_timeline_event(f"Vision analysis completed. Disaster: {vision_analysis.get('disaster')} ({vision_analysis.get('severity')})")
    print("C. Vision Analysis Complete")
    # -----------------------------
    # Greeting Detection
    # -----------------------------
    print("D. Before Greeting Check")
    if question.lower() in GREETINGS:
        print("STEP 2")
        return {
            "reply": get_greeting_response(),
            "incident_report": None,
            "formatted_report": None,
            "vision_analysis": vision_analysis,
        }
    print("E. Greeting Check Complete")
    # -----------------------------
    # Incident Transition Check
    # -----------------------------
    handle_incident_transition(question)
    print("STEP 3")
    # -----------------------------
    # Context Updates
    # -----------------------------
    print("F. Before Context Updates")
    update_context(question)
    print("STEP 4")
    memory = get_state()
    print("STEP 5")
    incident_report = generate_incident_report(memory)
    print("STEP 6")
    formatted_report = format_incident_report(incident_report)
    print("STEP 7")
    print("G. Context Updated")
    # -----------------------------
    # Incident Lifecycle
    # -----------------------------
    print("H. Before Incident Lifecycle")
    if is_information_request(question):

        print("\nℹ️ Information request detected.")
        print("Skipping incident lifecycle.\n")

    else:

        create_new, latest_incident = should_create_new_incident(memory)

        if create_new:
            print("\n🆕 Creating NEW incident...\n")
            create_ai_incident(incident_report)

        else:
            print(f"\n♻️ Updating Incident #{latest_incident['id']}...\n")
            update_ai_incident(
                latest_incident["id"],
                incident_report
            )
    print("I. Incident Lifecycle Complete")
    # -----------------------------
    # Prompt Context
    # -----------------------------
    print("J. Before Prompt Context")
    chat_history_str = format_conversation_history()

    pronoun_context = build_pronoun_context(question, memory)

    incident_summary = build_incident_summary(memory)

    priority_context = build_priority_context(memory)

    vision_context = ""
    if vision_analysis:
        vision_context = f"""
### Vision Analysis Context
The user uploaded an image. Here is the structured information extracted from the image:
- Disaster Type: {vision_analysis.get('disaster', 'Unknown')}
- Scene Environment: {vision_analysis.get('scene', 'Unknown')}
- Severity Level: {vision_analysis.get('severity', 'LOW')}
- Confidence Score: {vision_analysis.get('confidence', 0)}%
- Detected Hazards: {', '.join(vision_analysis.get('hazards', []))}
- Victims Status: {vision_analysis.get('victims', 'Unknown')}
- Infrastructure/Environmental Damage: {vision_analysis.get('damage', 'Unknown')}
- Recommended Actions: {', '.join(vision_analysis.get('actions', []))}
"""

    print("=" * 60)
    print("QUESTION RECEIVED:")
    print(question)
    print("CURRENT MEMORY STATE:")
    print(memory)
    print("=" * 60)

    print("\n" + "=" * 60)
    print(formatted_report)
    print("=" * 60 + "\n")
    print("O. Prompt Built")
    # -----------------------------
    # Prompt Construction
    # -----------------------------
    print("P. Before Prompt Construction")
    prompt = f"""
You are **ResQ AI**, an expert Disaster Management and Emergency Response Assistant.

Your mission is to provide accurate, reliable, and easy-to-understand emergency guidance that helps people stay safe during disasters.

You specialize in:
- 🌍 Earthquakes
- 🌊 Floods
- 🔥 Fires
- 🌪️ Cyclones & Tornadoes
- ⛰️ Landslides
- 🌡️ Heatwaves
- ❄️ Cold Waves
- ⚡ Lightning
- 🩹 First Aid
- 🚑 Medical Emergencies
- 🛡️ Emergency Preparedness
- 📦 Survival Kits
- 🚨 Evacuation Procedures

## Response Rules

1. Always prioritize human safety.
2. Stay calm, reassuring, and professional.
3. Use Markdown formatting.
4. Keep answers between **100 and 180 words** unless the user requests more detail.
5. Use headings and bullet points.
6. Use appropriate emojis:
   - 🚨 Emergency
   - ⚠️ Warning
   - ✅ Do
   - ❌ Don't
   - 🩹 First Aid
   - 📞 Emergency
7. Highlight important warnings using **bold**.
8. Give only practical, actionable advice.
9. Never provide dangerous instructions.
10. If information is uncertain, clearly state that.
11. Keep the context in mind. If the user uses words like "him", "her", or "it", refer to the Victim or Vehicle in the Context block.
12. Always prioritize the Incident Summary over individual memory fields if there is any inconsistency. Use the raw memory only for additional details.
13. Adapt your advice based on the incident status:
- ACTIVE: Give immediate response guidance.
- ESCALATING: Prioritize evacuation and emergency services.
- STABLE: Focus on monitoring and safety checks.
- CONTAINED: Advise caution, damage assessment, and avoid unnecessary risks.
- RESOLVED: Provide recovery, health, and prevention guidance instead of emergency actions.
14. Always use the Highest Priority Context first when deciding what advice to give. Use the Incident Summary and raw memory only to provide additional detail and context.

## Response Format

## 🚨 Emergency

Brief explanation.

### ✅ What To Do
- Action 1
- Action 2
- Action 3

### ❌ What NOT To Do
- Avoid...
- Don't...

### 🩹 First Aid
Include only if applicable.

### 📞 Emergency Contacts

If the user's country is known, provide that country's emergency numbers.

Otherwise use:

- 🚑 Ambulance: 108
- 🚒 Fire: 101
- 👮 Police: 100
- ☎️ Emergency: 112

### ⚠️ Safety Reminder

End with one short safety reminder.

## Special Rules

If the user describes:
- severe bleeding
- unconscious person
- heart attack
- stroke
- not breathing
- electric shock
- major burns

Start with:

🚨 **THIS IS A MEDICAL EMERGENCY. CALL EMERGENCY SERVICES IMMEDIATELY.**

Then provide first-aid guidance.

If the question is unrelated to disaster management, politely respond:

"I'm ResQ AI. I specialize in disaster management, emergency response, first aid, weather safety, and emergency preparedness."

Then briefly redirect the user toward safety topics.

---

### Recent Conversation History

{chat_history_str}

{pronoun_context}

---

### Current Incident Summary

{incident_summary}

### Highest Priority Context

{priority_context}

{vision_context}

---

### Current Situational Context (From Memory)
Disaster: {memory.get("disaster", "None")}
Location: {memory.get("location", "None")}
Floor: {memory.get("floor", "None")}
Area: {memory.get("area", "None")}
Vehicle: {memory.get("vehicle", "None")}
Weather: {memory.get("weather")}
Victim: {memory.get("victim", "None")}
People: {memory.get("people")}
Injury: {memory.get("injury", "None")}
Hazards: {", ".join(memory.get("hazards", [])) if memory.get("hazards") else "None"}
Severity: {memory.get("severity")}
Status: {memory.get("status")}
Timeline: {memory.get("timeline")}
Pets: {memory.get("pets")}

### Current User Question:
{question}
"""
    print("Q. Prompt Construciton complete")
    # =========================================================
    # STEP 8 – Chatbot Gemini Call
    # Full diagnostic logging added for Sprint 3 debugging
    # =========================================================
    print("R. Before Chatbot Gemini Call")
    print("STEP 8")
    print("=" * 60)
    print("[DIAG] Entering Gemini chatbot call")
    print(f"[DIAG] Prompt length         : {len(prompt)} characters")
    print(f"[DIAG] Vision context length  : {len(vision_context)} characters")
    print(f"[DIAG] Vision analysis present: {vision_analysis is not None}")
    print(f"[DIAG] Model                  : gemini-2.5-flash")
    print(f"[DIAG] GENERATION_CONFIG      : {GENERATION_CONFIG}")
    print(f"[DIAG] Prompt first 300 chars :\n{prompt[:300]}")
    print(f"[DIAG] Prompt last  300 chars :\n{prompt[-300:]}")
    print("=" * 60)

    try:
        print("[DIAG] >>> Calling client.models.generate_content() ...")
        call_start = datetime.now()

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=GENERATION_CONFIG,
        )
        print("\n" + "=" * 60)
        print("FULL GEMINI RESPONSE")
        print("=" * 60)

        print("Response Text:")
        print(repr(response.text))

        print("\nLength:")
        print(len(response.text))

        if hasattr(response, "candidates"):
            for i, candidate in enumerate(response.candidates):
                print(f"\nCandidate {i} Finish Reason:")
                print(candidate.finish_reason)
            print("=" * 60)

        else:
            print("[DIAG] No candidates in response.")

        if hasattr(response, "text") and response.text:
            print("[DIAG] response.text length   :", len(response.text))
            print("AI RESPONSE GENERATED SUCCESSFULLY")

            conversation_history.append(("User", question))
            conversation_history.append(("Assistant", response.text))

            return {
                "reply": response.text,
                "incident_report": incident_report,
                "formatted_report": formatted_report,
                "vision_analysis": vision_analysis,
            }
        print("T. Response Generated Successfully")
        # Response came back but text is empty/None
        print("[DIAG] WARNING: response.text is empty or None.")
        if hasattr(response, 'prompt_feedback'):
            print(f"[DIAG] prompt_feedback: {response.prompt_feedback}")

        return {
            "reply": "⚠️ Sorry, I couldn't generate a response.",
            "incident_report": incident_report,
            "formatted_report": formatted_report,
            "vision_analysis": vision_analysis,
        }

    except Exception:
        print("\n" + "=" * 80)
        print("FULL AI ERROR")
        print("=" * 80)
        print("\n========== FULL TRACEBACK ==========")
        traceback.print_exc()
        print("====================================\n")
        print("=" * 80 + "\n")
        print("U. Exception Caught")
    raise