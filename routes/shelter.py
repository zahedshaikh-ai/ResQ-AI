"""
Shelter Routes
Provides Shelter REST API with complete CRUD operations, capacity updates, and geospatial sorting.
"""

import logging
from flask import Blueprint, jsonify, request
from routes.auth import role_required
from services.shelter_service import (
    get_all_shelters,
    get_shelter,
    get_open_shelters,
    get_shelter_statistics,
    get_available_beds,
    find_nearest_shelter,
    create_shelter,
    update_shelter,
    update_shelter_capacity,
    delete_shelter,
    get_shelters_sorted_by_distance,
)

logger = logging.getLogger(__name__)

shelter_bp = Blueprint("shelter", __name__)


@shelter_bp.route("/api/shelters", methods=["GET"])
def shelters():
    """Return all shelters or shelters sorted by proximity if lat & lon provided."""
    lat = request.args.get("lat", type=float)
    lon = request.args.get("lon", type=float)

    if lat is not None or lon is not None:
        if lat is None or lon is None or not (-90.0 <= lat <= 90.0) or not (-180.0 <= lon <= 180.0):
            return jsonify({
                "success": False,
                "error": "Valid latitude (-90 to 90) and longitude (-180 to 180) are required."
            }), 400
        shelters_list = get_shelters_sorted_by_distance(lat, lon)
    else:
        shelters_list = get_all_shelters()

    return jsonify({
        "success": True,
        "count": len(shelters_list),
        "shelters": shelters_list
    }), 200


@shelter_bp.route("/api/shelters/<int:shelter_id>", methods=["GET"])
def shelter(shelter_id):
    """Return one shelter by ID."""
    shelter_data = get_shelter(shelter_id)
    if shelter_data is None:
        return jsonify({
            "success": False,
            "error": "Shelter not found"
        }), 404

    return jsonify({
        "success": True,
        "shelter": shelter_data
    }), 200


@shelter_bp.route("/api/shelters", methods=["POST"])
@role_required("ADMIN", "DISPATCHER")
def add_shelter():
    """Create a new shelter."""
    data = request.get_json(silent=True)
    if not data:
        return jsonify({
            "success": False,
            "error": "JSON request body is required."
        }), 400

    try:
        shelter_id = create_shelter(data)
        created = get_shelter(shelter_id)
        return jsonify({
            "success": True,
            "message": "Shelter created successfully.",
            "shelter": created
        }), 201
    except ValueError as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 400
    except Exception as e:
        logger.exception("Failed to create shelter: %s", e)
        return jsonify({
            "success": False,
            "error": "Internal server error creating shelter."
        }), 500


@shelter_bp.route("/api/shelters/<int:shelter_id>", methods=["PUT"])
@role_required("ADMIN", "DISPATCHER")
def edit_shelter(shelter_id):
    """Update general shelter information."""
    data = request.get_json(silent=True)
    if not data:
        return jsonify({
            "success": False,
            "error": "JSON request body is required."
        }), 400

    try:
        updated = update_shelter(shelter_id, data)
        if not updated:
            return jsonify({
                "success": False,
                "error": "Shelter not found."
            }), 404

        return jsonify({
            "success": True,
            "message": "Shelter updated successfully.",
            "shelter": updated
        }), 200
    except ValueError as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 400
    except Exception as e:
        logger.exception("Failed to update shelter: %s", e)
        return jsonify({
            "success": False,
            "error": "Internal server error updating shelter."
        }), 500


@shelter_bp.route("/api/shelters/<int:shelter_id>/capacity", methods=["PUT"])
@role_required("ADMIN", "DISPATCHER", "RESPONDER")
def edit_capacity(shelter_id):
    """Update shelter capacity and occupied bed counts."""
    data = request.get_json(silent=True)
    if not data:
        return jsonify({
            "success": False,
            "error": "JSON request body is required."
        }), 400

    occupied = data.get("occupied")
    capacity = data.get("capacity")
    status_override = data.get("status")

    try:
        updated = update_shelter_capacity(
            shelter_id,
            occupied=occupied,
            capacity=capacity,
            status_override=status_override,
        )
        if not updated:
            return jsonify({
                "success": False,
                "error": "Shelter not found."
            }), 404

        return jsonify({
            "success": True,
            "message": "Shelter capacity updated successfully.",
            "shelter": updated
        }), 200
    except ValueError as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 400
    except Exception as e:
        logger.exception("Failed to update shelter capacity: %s", e)
        return jsonify({
            "success": False,
            "error": "Internal server error updating shelter capacity."
        }), 500


@shelter_bp.route("/api/shelters/<int:shelter_id>", methods=["DELETE"])
@role_required("ADMIN", "DISPATCHER")
def remove_shelter(shelter_id):
    """Delete a shelter record."""
    try:
        deleted = delete_shelter(shelter_id)
        if not deleted:
            return jsonify({
                "success": False,
                "error": "Shelter not found."
            }), 404

        return jsonify({
            "success": True,
            "message": f"Shelter #{shelter_id} deleted successfully."
        }), 200
    except Exception as e:
        logger.exception("Failed to delete shelter: %s", e)
        return jsonify({
            "success": False,
            "error": "Internal server error deleting shelter."
        }), 500


@shelter_bp.route("/api/shelters/open", methods=["GET"])
def open_shelters():
    """Return all open shelters."""
    return jsonify({
        "success": True,
        "shelters": get_open_shelters()
    }), 200


@shelter_bp.route("/api/shelters/statistics", methods=["GET"])
def shelter_statistics():
    """Return shelter statistics."""
    return jsonify({
        "success": True,
        "statistics": get_shelter_statistics()
    }), 200


@shelter_bp.route("/api/shelters/beds", methods=["GET"])
def available_beds():
    """Return available beds total."""
    return jsonify({
        "success": True,
        "available_beds": get_available_beds()
    }), 200


@shelter_bp.route("/api/shelters/nearest", methods=["GET"])
def nearest_shelter():
    """Find nearest shelter to given coordinates."""
    latitude = request.args.get("lat", type=float)
    longitude = request.args.get("lon", type=float)

    if latitude is None or longitude is None:
        return jsonify({
            "success": False,
            "error": "Latitude and longitude are required."
        }), 400

    if not (-90.0 <= latitude <= 90.0) or not (-180.0 <= longitude <= 180.0):
        return jsonify({
            "success": False,
            "error": "Latitude (-90 to 90) and longitude (-180 to 180) must be within valid ranges."
        }), 400

    shelter_data = find_nearest_shelter(latitude, longitude)
    if shelter_data is None:
        return jsonify({
            "success": False,
            "error": "No available shelter found."
        }), 404

    return jsonify({
        "success": True,
        "nearest_shelter": shelter_data
    }), 200
