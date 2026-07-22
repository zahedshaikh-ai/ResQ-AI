"""
Context Prioritizer
Ranks incident information by importance before sending it to Gemini.
"""


def build_priority_context(memory: dict) -> str:

    sections = []

    # -----------------------------
    # Highest Priority
    # -----------------------------

    if memory.get("severity"):
        sections.append(
            f"🚨 Severity: {memory['severity']}"
        )

    if memory.get("status"):
        sections.append(
            f"📈 Incident Status: {memory['status']}"
        )

    # -----------------------------
    # Immediate Threats
    # -----------------------------

    if memory.get("hazards"):
        hazards = ", ".join(memory["hazards"])
        sections.append(
            f"⚠️ Hazards: {hazards}"
        )

    if memory.get("injury"):
        sections.append(
            f"🩹 Injury: {memory['injury']}"
        )

    # -----------------------------
    # Victims
    # -----------------------------

    if memory.get("victim"):
        sections.append(
            f"👤 Primary Victim: {memory['victim']}"
        )

    if memory.get("people"):
        people = ", ".join(memory["people"])
        sections.append(
            f"👥 Other People: {people}"
        )

    if memory.get("pets"):
        pets = ", ".join(memory["pets"])
        sections.append(
            f"🐾 Pets: {pets}"
        )

    # -----------------------------
    # Location
    # -----------------------------

    if memory.get("location"):
        sections.append(
            f"📍 Location: {memory['location']}"
        )

    if memory.get("building"):
        sections.append(
            f"🏢 Building: {memory['building']}"
        )

    if memory.get("floor"):
        sections.append(
            f"🏢 Floor: {memory['floor']}"
        )

    if memory.get("area"):
        sections.append(
            f"🚪 Area: {memory['area']}"
        )

    # -----------------------------
    # Environment
    # -----------------------------

    if memory.get("weather"):
        sections.append(
            f"🌦️ Weather: {memory['weather']}"
        )

    if memory.get("vehicle"):
        sections.append(
            f"🚗 Vehicle: {memory['vehicle']}"
        )

    if not sections:
        return "No critical context available."

    return "\n".join(sections)