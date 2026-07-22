"""
Incident Report Formatter
"""


def format_incident_report(report: dict) -> str:
    """
    Convert an incident report dictionary into
    a clean human-readable report.
    """

    severity_icons = {
        "LOW": "🟢",
        "MEDIUM": "🟡",
        "HIGH": "🟠",
        "CRITICAL": "🔴"
    }

    status_icons = {
        "ACTIVE": "🟢",
        "ESCALATING": "🔴",
        "STABLE": "🟡",
        "CONTAINED": "🟠",
        "RESOLVED": "✅"
    }

    disaster_icons = {
        "fire": "🔥",
        "flood": "🌊",
        "earthquake": "🌍",
        "cyclone": "🌪",
        "landslide": "⛰️"
    }

    disaster = report.get("incident_type", "Unknown")

    disaster_icon = disaster_icons.get(
        disaster.lower(),
        "🚨"
    )

    severity = report.get("severity", "LOW")

    severity_icon = severity_icons.get(
        severity,
        "⚪"
    )

    status = report.get("status", "ACTIVE")

    status_icon = status_icons.get(
        status,
        "⚪"
    )

    hazards = report.get("hazards", [])

    if hazards:
        hazards_text = "\n".join(
            f"• {h.title()}"
            for h in hazards
        )
    else:
        hazards_text = "None"

    timeline = report.get("timeline", [])

    if timeline:
        timeline_text = "\n".join(
            f"• {item}"
            for item in timeline
        )
    else:
        timeline_text = "No events recorded."

    formatted = f"""
📄 INCIDENT REPORT

Incident ID
{report['incident_id']}

Timestamp
{report['timestamp']}

Incident Type
{disaster_icon} {disaster.title()}

Severity
{severity_icon} {severity}

Status
{status_icon} {status}

Location
🏠 {report.get("location")}

Floor
{report.get("floor")}

Area
{report.get("area")}

Victim
{report.get("victim")}

Weather
{report.get("weather")}

Hazards
{hazards_text}

Timeline
{timeline_text}
"""

    return formatted.strip()