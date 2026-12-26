"""
services/emergency_data.py
--------------------------
Verified, offline-accessible emergency contact directory and
evidence-based disaster preparedness / first-aid guidance.

Works with zero AI API or external network dependency so critical
safety information stays available during outages.
"""

from typing import Any, Dict, List

INDIA_EMERGENCY_CONTACTS: List[Dict[str, str]] = [
    {
        "number": "112",
        "service": "National Emergency Number (ERSS)",
        "category": "All Emergencies",
        "description": "Unified pan-India emergency response for Police, Fire, and Medical/Ambulance emergencies.",
        "priority": "PRIMARY",
        "region": "India (National)",
        "source": "Emergency Response Support System (ERSS), Ministry of Home Affairs, Govt. of India",
    },
    {
        "number": "100",
        "service": "Police",
        "category": "Law Enforcement",
        "description": "Direct police control room helpline (integrated with 112 in most states/UTs).",
        "priority": "HIGH",
        "region": "India (National)",
        "source": "Ministry of Home Affairs, Govt. of India",
    },
    {
        "number": "101",
        "service": "Fire & Rescue Services",
        "category": "Fire",
        "description": "Direct fire brigade and rescue emergency helpline (integrated with 112).",
        "priority": "HIGH",
        "region": "India (National)",
        "source": "Ministry of Home Affairs, Govt. of India",
    },
    {
        "number": "108",
        "service": "Emergency Ambulance / Disaster Medical Services",
        "category": "Medical",
        "description": "Free emergency medical and ambulance dispatch across participating Indian states.",
        "priority": "HIGH",
        "region": "India (Multi-State)",
        "source": "National Health Mission / State Emergency Medical Services",
    },
    {
        "number": "1078",
        "service": "NDMA Disaster Management Helpline",
        "category": "Disaster Management",
        "description": "National Disaster Management Authority helpline for floods, earthquakes, cyclones, and major calamities.",
        "priority": "HIGH",
        "region": "India (National)",
        "source": "National Disaster Management Authority (NDMA), Govt. of India",
    },
]

DISASTER_GUIDANCE: Dict[str, Dict[str, Any]] = {
    "flood": {
        "title": "Flood & Flash Flood",
        "icon": "🌊",
        "summary": "Move immediately to higher ground and stay away from moving or standing floodwater.",
        "immediate_actions": [
            "Call 112 (India) or local emergency services immediately if anyone is trapped or in danger.",
            "Move to higher ground or an upper floor away from basements and drainage channels.",
            "Follow evacuation orders issued by official local authorities or NDMA/SDMA.",
            "Turn off main electricity and gas valves only if you can do so safely without standing in water.",
        ],
        "safety_precautions": [
            "Keep an emergency kit with clean drinking water, flashlight, power bank, medicines, and dry documents.",
            "Monitor official weather bulletins (IMD / local administration).",
            "Boil or purify drinking water before use after flooding.",
        ],
        "actions_to_avoid": [
            "Do NOT walk, swim, or drive through moving floodwater.",
            "Do NOT touch wet electrical appliances, breaker panels, or downed power lines.",
            "Do NOT return to flooded structures until authorities declare them safe.",
        ],
        "checklist": [
            "Move valuables, medicines, and ID documents to an elevated waterproof bag.",
            "Charge mobile phones and prepare battery-powered radio/flashlight.",
            "Identify the nearest designated open relief shelter on higher ground.",
        ],
    },
    "earthquake": {
        "title": "Earthquake",
        "icon": "⛰️",
        "summary": "Protect yourself during shaking with Drop, Cover, and Hold On; expect aftershocks.",
        "immediate_actions": [
            "DROP to your hands and knees, take COVER under a sturdy table or desk, and HOLD ON until shaking stops.",
            "Stay away from glass windows, shelves, heavy furniture, and exterior walls.",
            "If outdoors, move to an open area away from buildings, trees, streetlights, and utility wires.",
            "After shaking stops, evacuate calmly using stairs if the building appears damaged; call 112 if trapped or injured.",
        ],
        "safety_precautions": [
            "Expect aftershocks and stay clear of damaged structures.",
            "Check for gas leaks (smell/hissing); leave immediately if suspected and avoid open flames or switches.",
            "Wear sturdy shoes to protect feet from broken glass and debris.",
        ],
        "actions_to_avoid": [
            "Do NOT use elevators during or immediately after an earthquake.",
            "Do NOT run outside while shaking is actively occurring.",
            "Do NOT light matches or operate electrical switches if gas odor is present.",
        ],
        "checklist": [
            "Know safe cover spots in every room.",
            "Store heavy items on lower shelves.",
            "Keep shoes, flashlight, whistle, and first-aid kit accessible.",
        ],
    },
    "fire": {
        "title": "Fire & Smoke Emergency",
        "icon": "🔥",
        "summary": "Evacuate immediately, stay low beneath smoke, and call Fire Services (101 / 112).",
        "immediate_actions": [
            "Alert everyone nearby, activate the fire alarm if safe, and evacuate immediately via stairs.",
            "Call 101 or 112 once you are safely outside.",
            "Stay low to the floor under smoke where air is cleaner and cooler.",
            "If clothing catches fire: Stop, Drop, and Roll while covering your face.",
        ],
        "safety_precautions": [
            "Check closed doors with the back of your hand before opening; if hot, use an alternate exit.",
            "If trapped, close doors between you and the fire, seal gaps with damp cloth, and signal from a window.",
            "Move well away from the building to a designated assembly point.",
        ],
        "actions_to_avoid": [
            "Do NOT use elevators during a fire.",
            "Do NOT re-enter a burning or smoke-filled building for belongings.",
            "Do NOT throw water on grease or electrical fires.",
        ],
        "checklist": [
            "Verify two clear exit routes from your location.",
            "Keep exits and stairwells unobstructed.",
            "Maintain working smoke alarms and serviced fire extinguishers.",
        ],
    },
    "cyclone": {
        "title": "Cyclone & Severe Windstorm",
        "icon": "🌪️",
        "summary": "Shelter indoors away from windows, evacuate coastal/low-lying zones when ordered.",
        "immediate_actions": [
            "Move into a sturdy interior room or designated cyclone shelter before winds arrive.",
            "Follow official evacuation instructions from local authorities, IMD, and NDMA (1078).",
            "Call 112 if facing life-threatening danger or structural collapse.",
            "Keep phones charged and monitor official radio/government alerts.",
        ],
        "safety_precautions": [
            "Secure loose outdoor objects, doors, and windows ahead of landfall.",
            "Store clean drinking water, non-perishable food, and essential medications for at least 72 hours.",
            "Wait inside during the brief calm of a cyclone 'eye' until authorities give the all-clear.",
        ],
        "actions_to_avoid": [
            "Do NOT go outdoors during peak winds or venture toward coasts and beaches.",
            "Do NOT shelter under trees, hoardings, or fragile metal roofs.",
            "Do NOT touch fallen electric lines after the storm.",
        ],
        "checklist": [
            "Emergency kit: water, dry rations, torch, extra batteries, medicines, ID copies.",
            "Verify drainage around your home and park vehicles clear of trees.",
            "Share your shelter plan with family members.",
        ],
    },
    "landslide": {
        "title": "Landslide & Mudslide",
        "icon": "🪨",
        "summary": "Move quickly away from the path of sliding soil, rocks, or debris toward stable high ground.",
        "immediate_actions": [
            "Leave the area immediately if you notice cracking slopes, tilting trees/poles, or rumbling sounds.",
            "Call 112 or 1078 (NDMA) to report active slides or trapped individuals.",
            "Move perpendicular to the slide path toward solid higher ground if caught outside.",
            "If unable to escape indoors, move to an upper floor and curl away from windows.",
        ],
        "safety_precautions": [
            "Stay alert during and after intense or prolonged rainfall in hilly terrain.",
            "Listen for official road-closure and evacuation advisories.",
            "Watch for flooding or secondary slides downstream.",
        ],
        "actions_to_avoid": [
            "Do NOT cross flowing mud, debris-covered roads, or freshly destabilized slopes.",
            "Do NOT return to the slide zone until qualified engineers/authorities confirm stability.",
            "Do NOT sleep in ground-floor rooms facing steep wet slopes during heavy rain.",
        ],
        "checklist": [
            "Identify alternate hill routes away from steep embankments.",
            "Report blocked drains and slope seepage to local authorities early.",
            "Keep emergency supplies packed during monsoon warnings.",
        ],
    },
    "heatwave": {
        "title": "Heatwave & Extreme Heat",
        "icon": "🌡️",
        "summary": "Stay cool, hydrate regularly, and treat signs of heat stroke as a medical emergency.",
        "immediate_actions": [
            "Move to shade or a cool/air-conditioned indoor space immediately if feeling dizzy, nauseous, or faint.",
            "Call 108 or 112 immediately for suspected heat stroke (confusion, fainting, hot dry skin, or high body temperature).",
            "Cool the person with damp cloths, fanning, and shade while awaiting medical help.",
            "Offer small sips of cool water/ORS only if the person is fully alert and able to swallow.",
        ],
        "safety_precautions": [
            "Drink water regularly even if not thirsty; avoid heavy outdoor exertion between 12:00 PM and 4:00 PM.",
            "Wear light, loose, breathable cotton clothing and cover your head outdoors.",
            "Check on elderly relatives, children, pregnant individuals, and outdoor workers.",
        ],
        "actions_to_avoid": [
            "Do NOT leave children, elderly persons, or pets inside parked vehicles.",
            "Do NOT give fluids to an unconscious or confused person.",
            "Do NOT rely on alcohol or excessive caffeinated drinks for hydration.",
        ],
        "checklist": [
            "Stock Oral Rehydration Salts (ORS) and clean drinking water.",
            "Keep curtains/blinds closed during peak afternoon sun.",
            "Know locations of nearby clinics or cooling centers.",
        ],
    },
    "lightning": {
        "title": "Lightning & Thunderstorm",
        "icon": "⚡",
        "summary": "When thunder roars, go indoors into an enclosed building or metal-topped hardtop vehicle.",
        "immediate_actions": [
            "Move immediately into a fully enclosed sturdy building or hard-topped metal vehicle.",
            "If someone is struck by lightning, call 108 / 112 immediately; it is safe to touch them to give first aid.",
            "Wait at least 30 minutes after the last thunderclap before resuming outdoor activity.",
        ],
        "safety_precautions": [
            "Stay away from windows, doors, plumbing fixtures, and corded electronics indoors.",
            "Unplug non-essential appliances before storms arrive if safe to do so.",
        ],
        "actions_to_avoid": [
            "Do NOT shelter under isolated trees, tall poles, metal fences, or open sheds.",
            "Do NOT stay in open water, swimming pools, or open fields.",
            "Do NOT use corded telephones or take showers during lightning.",
        ],
        "checklist": [
            "Track official thunderstorm alerts before outdoor travel.",
            "Keep a flashlight ready for sudden power outages.",
        ],
    },
    "severe weather": {
        "title": "Severe Weather & Storms",
        "icon": "⛈️",
        "summary": "Shelter indoors, avoid unnecessary travel, and follow official meteorological bulletins.",
        "immediate_actions": [
            "Move indoors away from windows and falling-debris hazards.",
            "Call 112 for urgent life-threatening situations.",
            "Monitor official government weather alerts and local administration updates.",
        ],
        "safety_precautions": [
            "Keep mobile devices charged and emergency supplies accessible.",
            "Avoid driving during poor visibility, hail, or standing water.",
        ],
        "actions_to_avoid": [
            "Do NOT travel through flooded roads or touch downed power cables.",
            "Do NOT rely on unverified social media rumors.",
        ],
        "checklist": [
            "Flashlight, clean water, first-aid kit, medicines, and important documents ready.",
        ],
    },
    "other": {
        "title": "General Emergency Assistance",
        "icon": "🚨",
        "summary": "Prioritize immediate personal safety, move away from hazards, and contact official emergency services.",
        "immediate_actions": [
            "If there is immediate danger to life, call 112 (India) or your local official emergency number right away.",
            "Move yourself and others away from visible hazards (smoke, fire, floodwater, unstable structures, traffic).",
            "Follow instructions from trained first responders and local authorities.",
        ],
        "safety_precautions": [
            "Share your exact landmark or coordinates clearly with emergency dispatchers.",
            "Conserve phone battery once help has been contacted.",
            "Use basic, conservative first aid only within your training.",
        ],
        "actions_to_avoid": [
            "Do NOT enter hazardous zones without protective equipment and training.",
            "Do NOT move an injured person with suspected neck/spine injury unless they face immediate life-threatening danger.",
            "Do NOT treat AI guidance as a substitute for official emergency alerts or medical professionals.",
        ],
        "checklist": [
            "Store emergency contacts (112, 108, 101, 100, 1078) on your phone.",
            "Keep a basic first-aid kit and emergency water supply at home.",
        ],
    },
}

FIRST_AID_ESSENTIALS: List[Dict[str, Any]] = [
    {
        "topic": "Severe Bleeding",
        "steps": [
            "Ensure scene safety and call 108 / 112 immediately.",
            "Apply firm, direct pressure on the wound using a clean cloth or sterile dressing.",
            "Keep pressing continuously; add more cloth on top if soaked rather than lifting the first layer.",
        ],
        "caution": "Do not remove deeply embedded objects. Seek urgent professional medical care.",
    },
    {
        "topic": "Minor Thermal Burns",
        "steps": [
            "Cool the burn gently under cool (not ice-cold) running water for 10–20 minutes.",
            "Remove tight jewelry/watches near the area before swelling starts.",
            "Cover loosely with a clean, non-fluffy dressing or cling wrap.",
        ],
        "caution": "Do NOT apply ice, butter, oil, toothpaste, or pop blisters. Seek urgent care (108/112) for large, deep, facial, electrical, or chemical burns.",
    },
    {
        "topic": "Unresponsive Person",
        "steps": [
            "Check that the scene is safe, tap and shout to check responsiveness, and call 108 / 112 immediately.",
            "Follow dispatcher instructions for CPR if trained and the person is not breathing normally.",
            "Do not give food or liquids to an unconscious person.",
        ],
        "caution": "This is educational information only — not a medical diagnosis or replacement for certified first-aid training.",
    },
    {
        "topic": "Suspected Fracture / Spine Injury",
        "steps": [
            "Call 108 / 112 and keep the person calm and still.",
            "Avoid moving the person unless there is immediate danger (fire, collapse, rising water).",
            "Support the injured limb gently in the position found without attempting to straighten it.",
        ],
        "caution": "Never force a joint or bone back into place.",
    },
]

EDUCATIONAL_DISCLAIMER = (
    "Educational preparedness guidance only — not an official emergency alert, "
    "medical diagnosis, or substitute for professional first-aid/medical care. "
    "In an immediate emergency in India, dial 112."
)


def get_emergency_contacts(region: str = "IN") -> Dict[str, Any]:
    """Return verified emergency contact directory for the requested region."""
    region_code = (region or "IN").strip().upper()
    return {
        "region": region_code,
        "primary_number": "112" if region_code == "IN" else None,
        "verified": region_code == "IN",
        "contacts": INDIA_EMERGENCY_CONTACTS if region_code == "IN" else [],
        "note": (
            "India emergency numbers verified against ERSS (112) and NDMA (1078) public directories. "
            "Always confirm local regional helplines outside India."
            if region_code == "IN"
            else "Only India national emergency numbers are currently verified in ResQ AI. Please contact your country's official emergency service."
        ),
        "disclaimer": (
            "ResQ AI does NOT dispatch emergency services or contact government authorities. "
            "Call the official emergency number directly."
        ),
    }


def get_guidance_for_topic(topic: str = None) -> Dict[str, Any]:
    """Return evidence-based offline safety guidance matching a disaster topic."""
    key = (topic or "other").strip().lower()
    if key not in DISASTER_GUIDANCE:
        for candidate in DISASTER_GUIDANCE:
            if candidate != "other" and candidate in key:
                key = candidate
                break
        else:
            if any(w in key for w in ("storm", "rain", "thunder", "hail")):
                key = "severe weather"
            elif any(w in key for w in ("quake", "tremor", "seismic")):
                key = "earthquake"
            elif any(w in key for w in ("smoke", "burn", "wildfire")):
                key = "fire"
            elif any(w in key for w in ("hurricane", "typhoon", "tornado")):
                key = "cyclone"
            elif any(w in key for w in ("mudslide", "rockfall")):
                key = "landslide"
            elif any(w in key for w in ("heat", "sunstroke")):
                key = "heatwave"
            else:
                key = "other"
    return {
        "category": key,
        **DISASTER_GUIDANCE[key],
        "emergency_contacts": ["112 (National Emergency - India)", "108 (Ambulance)", "101 (Fire)", "1078 (NDMA)"],
        "disclaimer": EDUCATIONAL_DISCLAIMER,
    }


def get_all_guidance() -> Dict[str, Any]:
    """Return full offline preparedness and first-aid catalog."""
    return {
        "disasters": DISASTER_GUIDANCE,
        "first_aid": FIRST_AID_ESSENTIALS,
        "contacts": INDIA_EMERGENCY_CONTACTS,
        "disclaimer": EDUCATIONAL_DISCLAIMER,
    }
