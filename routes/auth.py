import secrets
from functools import wraps
from urllib.parse import urlparse
from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
    jsonify,
    current_app,
)
from models.user import (
    create_user,
    verify_user_credentials,
    get_user_by_id,
    list_users,
    update_user_role,
    ALLOWED_ROLES,
)
from services.rate_limiter import rate_limit

auth_bp = Blueprint("auth", __name__)


def _is_safe_redirect_url(target: str) -> bool:
    """Prevent open redirects by allowing only relative same-origin paths."""
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(target)
    if target.startswith("//"):
        return False
    return (not test_url.scheme and not test_url.netloc and target.startswith("/")) or (
        test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc
    )


def generate_csrf_token() -> str:
    """Ensure a per-session CSRF token exists and return it."""
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def validate_csrf_request() -> bool:
    """Verify the submitted CSRF token matches the active session token."""
    session_token = session.get("csrf_token")
    if not session_token:
        return True

    submitted = (
        request.headers.get("X-CSRFToken")
        or request.form.get("csrf_token")
        or (request.get_json(silent=True) or {}).get("csrf_token")
    )
    return bool(submitted and secrets.compare_digest(str(session_token), str(submitted)))


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            if request.is_json or request.path.startswith("/api/"):
                return jsonify({"success": False, "error": "Authentication required"}), 401
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("auth.login_view", next=request.url))
        return f(*args, **kwargs)
    return decorated_function


def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if "user_id" not in session:
                if request.is_json or request.path.startswith("/api/"):
                    return jsonify({"success": False, "error": "Authentication required"}), 401
                flash("Please log in to access this page.", "warning")
                return redirect(url_for("auth.login_view"))

            user_role = session.get("role", "PUBLIC_USER")
            if user_role != "ADMIN" and user_role not in roles:
                if request.is_json or request.path.startswith("/api/"):
                    return jsonify({"success": False, "error": "Forbidden: insufficient clearance"}), 403
                flash("You do not have permission to access this resource.", "danger")
                return redirect(url_for("home.dashboard"))
            return f(*args, **kwargs)
        return decorated_function
    return decorator


@auth_bp.route("/login", methods=["GET", "POST"])
@rate_limit(max_requests=15, window_seconds=60)
def login_view():
    if request.method == "GET":
        if "user_id" in session:
            return redirect(url_for("home.dashboard"))
        return render_template("login.html")

    if request.is_json:
        data = request.get_json(silent=True) or {}
        username = data.get("username", "")
        password = data.get("password", "")
    else:
        username = request.form.get("username", "")
        password = request.form.get("password", "")

    user = verify_user_credentials(username, password)
    if not user:
        if request.is_json:
            return jsonify({"success": False, "error": "Invalid username or password"}), 401
        flash("Invalid username or password. Please try again.", "danger")
        return render_template("login.html"), 401

    # Rotate CSRF token upon authentication
    session.pop("csrf_token", None)
    generate_csrf_token()
    session["user_id"] = user["id"]
    session["username"] = user["username"]
    session["email"] = user["email"]
    session["role"] = user["role"]

    if request.is_json:
        return jsonify({
            "success": True,
            "user": user,
            "csrf_token": session["csrf_token"],
            "redirect": url_for("home.dashboard"),
        })

    flash(f"Welcome back, {user['username']}!", "success")
    next_page = request.args.get("next", "")
    if next_page and _is_safe_redirect_url(next_page):
        return redirect(next_page)
    return redirect(url_for("home.dashboard"))


@auth_bp.route("/register", methods=["GET", "POST"])
@rate_limit(max_requests=10, window_seconds=60)
def register_view():
    if request.method == "GET":
        if "user_id" in session:
            return redirect(url_for("home.dashboard"))
        return render_template("register.html")

    if request.is_json:
        data = request.get_json(silent=True) or {}
        username = data.get("username", "")
        email = data.get("email", "")
        password = data.get("password", "")
    else:
        username = request.form.get("username", "")
        email = request.form.get("email", "")
        password = request.form.get("password", "")

    try:
        # Enforce PUBLIC_USER role on open signup to prevent privilege escalation
        user = create_user(
            username=username,
            email=email,
            password=password,
            role="PUBLIC_USER",
            allow_elevated_role=False,
        )
        session.pop("csrf_token", None)
        generate_csrf_token()
        session["user_id"] = user["id"]
        session["username"] = user["username"]
        session["email"] = user["email"]
        session["role"] = user["role"]

        if request.is_json:
            return jsonify({
                "success": True,
                "user": user,
                "csrf_token": session["csrf_token"],
                "redirect": url_for("home.dashboard"),
            }), 201

        flash("Account created successfully! You are now logged in.", "success")
        return redirect(url_for("home.dashboard"))
    except ValueError as e:
        if request.is_json:
            return jsonify({"success": False, "error": str(e)}), 400
        flash(str(e), "danger")
        return render_template("register.html"), 400


@auth_bp.route("/logout", methods=["GET", "POST"])
def logout_view():
    session.clear()
    if request.is_json:
        return jsonify({"success": True, "message": "Logged out successfully"})
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login_view"))


@auth_bp.route("/api/auth/me", methods=["GET"])
def current_user_api():
    if "user_id" not in session:
        return jsonify({"authenticated": False, "user": None})

    user = get_user_by_id(session["user_id"])
    if not user:
        session.clear()
        return jsonify({"authenticated": False, "user": None})

    return jsonify({
        "authenticated": True,
        "user": user,
        "csrf_token": generate_csrf_token(),
    })


@auth_bp.route("/api/auth/users", methods=["GET"])
@role_required("ADMIN")
def list_users_api():
    """Admin-only user directory."""
    users = list_users()
    return jsonify({"success": True, "users": users, "count": len(users)})


@auth_bp.route("/api/auth/users/<int:user_id>/role", methods=["PUT"])
@role_required("ADMIN")
def update_user_role_api(user_id):
    """Admin-only role assignment."""
    data = request.get_json(silent=True) or {}
    new_role = data.get("role")
    if not new_role:
        return jsonify({"success": False, "error": "Role is required."}), 400

    try:
        updated = update_user_role(user_id, new_role)
        if not updated:
            return jsonify({"success": False, "error": "User not found."}), 404
        return jsonify({"success": True, "user": updated}), 200
    except ValueError as e:
        return jsonify({"success": False, "error": str(e)}), 400
