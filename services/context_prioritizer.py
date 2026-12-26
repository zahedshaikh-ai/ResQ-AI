"""
context_prioritizer.py
----------------------
Context Prioritization Service

Builds a prioritized context summary from incident memory before
sending it to the AI model (Gemini). The goal is to provide the
most critical information first while keeping the prompt concise.
"""

from typing import Dict, List


# ------------------------------------------------------------------
# Helper Functions
# ------------------------------------------------------------------

def _add_field(sections: List[str], memory: Dict, key: str, label: str, icon: str):
    """
    Add a single-value field to the context.

    Args:
        sections: Output context list.
        memory: Incident memory dictionary.
        key: Dictionary key.
        label: Display label.
        icon: Emoji/icon prefix.
    """
    value = memory.get(key)

    if value:
        sections.append(f"{icon} {label}: {value}")


def _add_list_field(sections: List[str], memory: Dict, key: str, label: str, icon: str):
    """
    Add a list field to the context.

    Args:
        sections: Output context list.
        memory: Incident memory dictionary.
        key: Dictionary key.
        label: Display label.
        icon: Emoji/icon prefix.
    """
    values = memory.get(key)

    if values:
        sections.append(f"{icon} {label}: {', '.join(values)}")


# ------------------------------------------------------------------
# Context Builder
# ------------------------------------------------------------------

def build_priority_context(memory: Dict) -> str:
    """
    Build a prioritized context summary.

    Priority Order:
        1. Incident Severity & Status
        2. Hazards & Injuries
        3. Victims & People
        4. Location Details
        5. Environmental Information

    Args:
        memory (dict): Extracted incident memory.

    Returns:
        str: Formatted context for the AI.
    """

    sections: List[str] = []

    # ==============================================================
    # Priority 1: Critical Incident Information
    # ==============================================================

    _add_field(sections, memory, "severity", "Severity", "🚨")
    _add_field(sections, memory, "status", "Incident Status", "📈")

    # ==============================================================
    # Priority 2: Hazards
    # ==============================================================

    _add_list_field(sections, memory, "hazards", "Hazards", "⚠️")
    _add_field(sections, memory, "injury", "Injury", "🩹")

    # ==============================================================
    # Priority 3: Victims
    # ==============================================================

    _add_field(sections, memory, "victim", "Primary Victim", "👤")
    _add_list_field(sections, memory, "people", "Other People", "👥")
    _add_list_field(sections, memory, "pets", "Pets", "🐾")

    # ==============================================================
    # Priority 4: Location
    # ==============================================================

    _add_field(sections, memory, "location", "Location", "📍")
    _add_field(sections, memory, "building", "Building", "🏢")
    _add_field(sections, memory, "floor", "Floor", "🏢")
    _add_field(sections, memory, "area", "Area", "🚪")

    # ==============================================================
    # Priority 5: Environment
    # ==============================================================

    _add_field(sections, memory, "weather", "Weather", "🌦️")
    _add_field(sections, memory, "vehicle", "Vehicle", "🚗")

    # ==============================================================
    # Return Result
    # ==============================================================

    if not sections:
        return "No critical context available."

    return "\n".join(sections)