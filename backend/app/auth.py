from flask import Blueprint, jsonify, request
from flask_jwt_extended import create_access_token, get_jwt_identity, jwt_required

from app import login_limits
from app.extensions import db
from app.models import Admin


auth = Blueprint("auth", __name__, url_prefix="/api/auth")


def normalized_email(value):
    return value.strip().lower() if isinstance(value, str) else ""


@auth.post("/bootstrap")
def bootstrap_admin():
    if db.session.execute(db.select(Admin.admin_id).limit(1)).first():
        return jsonify(error="An administrator already exists"), 409

    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    email = normalized_email(data.get("email"))
    password = str(data.get("password", ""))
    if not name or not email or len(password) < 8:
        return jsonify(error="Name, email, and a password of at least 8 characters are required"), 400

    admin = Admin(name=name, email=email)
    admin.set_password(password)
    db.session.add(admin)
    db.session.commit()
    return jsonify(admin=admin.to_dict()), 201


@auth.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    email = normalized_email(data.get("email"))
    password = str(data.get("password", ""))
    account = ("account", login_limits.bucket_key("account", email))
    address = ("address", login_limits.bucket_key("address", login_limits.address_value(request.remote_addr)))
    try:
        reservation = login_limits.reserve([account, address])
    except login_limits.Blocked as blocked:
        return login_limits.blocked_response(blocked.retry_after)
    except login_limits.Unavailable:
        return login_limits.unavailable_response()

    admin = db.session.scalar(db.select(Admin).where(Admin.email == email))
    if admin is None or not admin.check_password(password):
        login_limits.record_failure(reservation)
        return jsonify(error="Invalid email or password"), 401

    login_limits.record_success(reservation, clear=[account])
    token = create_access_token(identity=str(admin.admin_id))
    return jsonify(access_token=token, admin=admin.to_dict())


@auth.get("/me")
@jwt_required()
def current_admin():
    admin = db.session.get(Admin, int(get_jwt_identity()))
    if admin is None:
        return jsonify(error="Administrator not found"), 404
    return jsonify(admin=admin.to_dict())


@auth.post("/change-password")
@jwt_required()
def change_password():
    admin = db.session.get(Admin, int(get_jwt_identity()))
    if admin is None:
        return jsonify(error="Administrator not found"), 404

    data = request.get_json(silent=True) or {}
    current_password = str(data.get("current_password", ""))
    new_password = str(data.get("new_password", ""))
    bucket = ("admin", login_limits.bucket_key("admin", admin.admin_id))
    try:
        reservation = login_limits.reserve([bucket])
    except login_limits.Blocked as blocked:
        return login_limits.blocked_response(blocked.retry_after)
    except login_limits.Unavailable:
        return login_limits.unavailable_response()
    if not admin.check_password(current_password):
        login_limits.record_failure(reservation)
        return jsonify(error="Current password is incorrect"), 401
    login_limits.record_success(reservation, clear=[bucket])
    if len(new_password) < 12:
        return jsonify(error="New password must contain at least 12 characters"), 400
    if current_password == new_password:
        return jsonify(error="New password must be different"), 400

    admin.set_password(new_password)
    db.session.commit()
    return jsonify(message="Password changed successfully")
