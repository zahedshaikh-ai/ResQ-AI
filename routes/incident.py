from flask import Blueprint
from flask import jsonify
from flask import request

incident_bp = Blueprint("incident",__name__)

@incident_bp.route("/api/report",methods=["POST"])
def report():

    incident=request.json

    return jsonify({
        "success":True,
        "incident":incident
    })