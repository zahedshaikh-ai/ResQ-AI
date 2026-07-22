"""
ResQ AI - Vision Analysis Service
Handles independent image understanding to extract structured disaster information.
"""

import json
import re
from typing import List
from pydantic import BaseModel, Field
from google import genai
from google.genai import types
from PIL import Image

from config import Config
from services.image_processor import validate_image

# Initialize the Gemini Client
client = genai.Client(api_key=Config.GEMINI_API_KEY)

# Define Pydantic Schema for Structured JSON Output
class DisasterAnalysis(BaseModel):
    disaster: str = Field(description="The type of disaster, e.g., Fire, Flood, Earthquake, Landslide, Cyclone, Building Collapse, Road Accident, etc.")
    scene: str = Field(description="The environment or location of the scene, e.g., Residential House, Forest, Highway, Office Building, River, etc.")
    severity: str = Field(description="The severity level of the disaster. Must be one of: LOW, MEDIUM, HIGH, CRITICAL")
    confidence: int = Field(description="Confidence of analysis as an integer percentage from 0 to 100")
    hazards: List[str] = Field(description="List of detected hazards, e.g., Smoke, Fire, Flood Water, Collapsed Structure, Debris, Gas Leak, etc.")
    victims: str = Field(description="Short description of victims, e.g., None Visible, Possible Victims, Multiple Injured People, etc.")
    damage: str = Field(description="Short sentence describing the infrastructure/environmental damage")
    actions: List[str] = Field(description="List of immediate emergency response actions, e.g., Evacuate immediately, Call fire department, Avoid smoke inhalation, etc.")


def get_default_analysis() -> dict:
    """Returns a default structure for disaster analysis."""
    return {
        "disaster": "Unknown",
        "scene": "Unknown",
        "severity": "MEDIUM",
        "confidence": 0,
        "hazards": [],
        "victims": "Unknown",
        "damage": "Unknown",
        "actions": []
    }


def sanitize_analysis(data: dict) -> dict:
    """
    Sanitizes and enforces types/values for the analysis dict,
    ensuring it matches the required schema even if Gemini returns partial matches.
    """
    default = get_default_analysis()
    if not isinstance(data, dict):
        return default

    result = {}
    result["disaster"] = str(data.get("disaster", default["disaster"]))
    result["scene"] = str(data.get("scene", default["scene"]))

    # Enforce allowed severity options
    severity = str(data.get("severity", default["severity"])).upper()
    if severity not in ["LOW", "MEDIUM", "HIGH", "CRITICAL"]:
        severity = default["severity"]
    result["severity"] = severity

    # Enforce integer confidence
    try:
        result["confidence"] = int(data.get("confidence", default["confidence"]))
    except (ValueError, TypeError):
        result["confidence"] = default["confidence"]

    # Enforce hazards as a list of strings
    hazards = data.get("hazards")
    if isinstance(hazards, list):
        result["hazards"] = [str(h) for h in hazards]
    else:
        result["hazards"] = [str(hazards)] if hazards else default["hazards"]

    result["victims"] = str(data.get("victims", default["victims"]))
    result["damage"] = str(data.get("damage", default["damage"]))

    # Enforce actions as a list of strings
    actions = data.get("actions")
    if isinstance(actions, list):
        result["actions"] = [str(a) for a in actions]
    else:
        result["actions"] = [str(actions)] if actions else default["actions"]

    return result


def repair_and_parse_json(text: str) -> dict:
    """
    Safely parses JSON output from the model. 
    Attempts repairs if markdown blocks or malformed characters are present.
    """
    if not text:
        return get_default_analysis()

    text = text.strip()

    # Attempt standard JSON loading
    try:
        data = json.loads(text)
        return sanitize_analysis(data)
    except json.JSONDecodeError:
        pass

    # Extract JSON block from markdown if present
    match = re.search(r"```json\s*(.*?)\s*```", text, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(1))
            return sanitize_analysis(data)
        except json.JSONDecodeError:
            text = match.group(1).strip()

    # Basic repair: locate the outer-most curly braces
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1:
        try:
            data = json.loads(text[start:end+1])
            return sanitize_analysis(data)
        except json.JSONDecodeError:
            pass

    return get_default_analysis()


def analyze_disaster_image(image_file) -> dict:
    """
    Perform independent image understanding.
    Accepts:
        - image_file: a file-like object containing an image.
    Returns:
        - A structured JSON dictionary conforming to the required schema.
    """
    # 1. Validate the image
    success, result = validate_image(image_file)
    if not success:
        print(f"[VISION SERVICE] Image validation failed: {result}")
        error_analysis = get_default_analysis()
        error_analysis["damage"] = f"Image validation failed: {result}"
        return error_analysis

    # At this point, result is the opened PIL Image object
    pil_image = result

    # 2. Build deterministic configuration with Schema validation
    config = types.GenerateContentConfig(
        temperature=0.1,  # Low temperature for deterministic behavior
        response_mime_type="application/json",
        response_schema=DisasterAnalysis,
    )

    prompt = (
        "Analyze the provided image of a disaster scene. Identify the disaster type, environment scene, "
        "severity (LOW, MEDIUM, HIGH, or CRITICAL), hazards, victims, infrastructure damage, and immediate emergency response actions. "
        "Return structured JSON matching the requested schema."
    )

    # 3. Call Gemini API
    try:
        response = client.models.generate_content(
            model="models/gemini-flash-latest",
            contents=[pil_image, prompt],
            config=config
        )

        if response.text:
            return repair_and_parse_json(response.text)
        else:
            print("[VISION SERVICE] Received empty response from Gemini.")
            return get_default_analysis()

    except Exception as e:
        print(f"[VISION SERVICE] API call failed: {e}")
        return get_default_analysis()
