from flask import Flask, jsonify, request, Blueprint
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_mail import Mail
from datetime import datetime, timedelta
import random
from models import db, User1, ConsentArtifact  # ✅ only import, don't redefine
from flask_mail import Message
import jwt  # ✅ add jwt here
from functools import wraps  # ✅ for decorator
from datetime import datetime, timedelta
from models import ConsentAuditLog
from models import ConsentPurpose
import os
app = Flask(__name__)

# ===============================
# CONFIGURATION
# ===============================
app.config['SECRET_KEY'] = 'supersecretkey'
app.config['SQLALCHEMY_DATABASE_URI'] = 'postgresql://chetan:mypassword@localhost:5432/roledb'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Mail Config
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = 'chetankumar66675@gmail.com'
app.config['MAIL_PASSWORD'] = 'wpxs bqvo zmet iery'

# ===============================
# EXTENSIONS INIT
# ===============================
db.init_app(app)  # ✅ use imported db
migrate = Migrate(app, db)
mail = Mail(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"

# ===============================
# BLUEPRINTS / ROUTES
# ===============================


# Flask app context me hi run karna
with app.app_context():
    purposes_data = [
        {
            "purpose_code": "account_creation",
            "title": "Account Creation",
            "description": "Allow us to create and maintain your user account.",
            "mandatory": True
        },
        {
            "purpose_code": "marketing",
            "title": "Marketing Communication",
            "description": "Allow us to send promotional messages and updates.",
            "mandatory": False
        },
        {
            "purpose_code": "analytics",
            "title": "Analytics Tracking",
            "description": "Allow collecting usage data for improving services.",
            "mandatory": False
        }
    ]

    for p in purposes_data:
        existing = ConsentPurpose.query.filter_by(purpose_code=p["purpose_code"]).first()
        if not existing:
            db.session.add(ConsentPurpose(**p))

    db.session.commit()
    print("Consent purposes added successfully.")


pending_users = {}
auth_bp = Blueprint("auth", __name__, url_prefix="/api")

@auth_bp.route("/register", methods=["POST"])
def register_user():
    data = request.get_json()
    name = data.get("name")
    email = data.get("email")
    phone = data.get("phone")
    password = data.get("password")

    if not all([name, email, phone, password]):
        return jsonify({"error": "All fields are required"}), 400

    if User1.query.filter((User1.email == email) | (User1.phone == phone)).first():
        return jsonify({"error": "User with this email or phone already exists"}), 400

    otp = str(random.randint(100000, 999999))
    expiry = datetime.utcnow() + timedelta(minutes=5)

    pending_users[email] = {
        "name": name,
        "email": email,
        "phone": phone,
        "password": password,
        "otp_code": otp,
        "otp_expiry": expiry,
        "used": False
    }

    # Send OTP via email
    try:
        msg = Message(
            subject="Your OTP Verification Code",
            sender=app.config["MAIL_USERNAME"],
            recipients=[email],
        )
        msg.body = f"""
Hello {name},

Your OTP for verification is: {otp}

It will expire in 5 minutes.

Thank you,
DPDP App
"""
        mail.send(msg)
        print(f"✅ OTP sent successfully to {email}")
    except Exception as e:
        print("❌ Error sending OTP email:", e)

    print(f"DEBUG OTP for {email}: {otp}")

    return jsonify({
        "message": "OTP generated and sent successfully. Verify to complete registration.",
        "email": email
    }), 201


# ===============================
# VERIFY OTP ROUTE (DB commit + token)
# ===============================
@auth_bp.route("/verify-otp", methods=["POST"])
def verify_otp():
    data = request.get_json()
    email = data.get("email")
    otp = data.get("otp")

    pending = pending_users.get(email)
    if not pending:
        return jsonify({"error": "No pending registration found for this email"}), 404

    if pending["used"]:
        return jsonify({"error": "OTP already used"}), 400

    if pending["otp_code"] != otp:
        return jsonify({"error": "Invalid OTP"}), 400

    if datetime.utcnow() > pending["otp_expiry"]:
        pending_users.pop(email)
        return jsonify({"error": "OTP expired"}), 400

    # Create User in DB
    user = User1(
        name=pending["name"],
        email=pending["email"],
        phone=pending["phone"],
        status="active"
    )
    user.set_password(pending["password"])
    db.session.add(user)
    db.session.commit()

    # Generate JWT Token
    token_payload = {
        "user_id": user.user_id,
        "email": user.email,
        "exp": datetime.utcnow() + timedelta(hours=1)
    }
    try:
        token = jwt.encode(token_payload, app.config["SECRET_KEY"], algorithm="HS256")
        if isinstance(token, bytes):
            token = token.decode("utf-8")
        print("✅ JWT Token generated:", token)
    except Exception as e:
        print("❌ JWT Error:", e)
        return jsonify({"error": "JWT generation failed"}), 500

    pending["used"] = True
    pending_users.pop(email, None)

    # Auto-create a consent placeholder (registration purpose)
    artifact = ConsentArtifact(
        user_id=user.user_id,
        purpose="account_creation",
        granted=True,
        language="en",
        method="auto",
        status="active"
    )
    db.session.add(artifact)
    db.session.flush()

    audit = ConsentAuditLog(
        artifact_id=artifact.id,
        action="auto_grant",
        initiator="system",
        ip=request.remote_addr
    )
    db.session.add(audit)
    db.session.commit()

    return jsonify({
        "message": "OTP verified successfully. User registered and consent recorded for account creation.",
        "token": token,
        "next_step": "/api/consent/collect"
    }), 200
# ===============================
# CONSENT ROUTE
# ===============================
consent_bp = Blueprint("consent", __name__, url_prefix="/api/consent")

def get_user_from_token():
    token = request.headers.get("Authorization")
    if not token:
        return None, "Missing token"

    if token.startswith("Bearer "):
        token = token.split(" ")[1]
    try:
        payload = jwt.decode(token, app.config["SECRET_KEY"], algorithms=["HS256"])
        user = User1.query.get(payload["user_id"])
        return user, None
    except Exception as e:
        return None, str(e)

# collect consent
@consent_bp.route("/collect", methods=["POST"])
def collect_consent():
    user, err = get_user_from_token()
    if not user:
        return jsonify({"error": "Unauthorized", "detail": err}), 401

    data = request.get_json()
    consents = data.get("consents", [])
    if not consents:
        return jsonify({"error": "No consents provided"}), 400

    created_artifacts = []
    for c in consents:
        purpose = c.get("purpose")
        granted = c.get("granted")
        if purpose is None or granted is None:
            continue
        artifact = ConsentArtifact(
            user_id=user.user_id,
            purpose=purpose,
            granted=granted,
            method="ui",
            language="en",
            status="active"
        )
        db.session.add(artifact)
        db.session.flush()

        audit = ConsentAuditLog(
            artifact_id=artifact.id,
            action="grant" if granted else "deny",
            initiator="user",
            ip=request.remote_addr
        )
        db.session.add(audit)
        created_artifacts.append(artifact.id)

    db.session.commit()
    return jsonify({"message": "Consent recorded", "artifacts": created_artifacts}), 201


# ===============================
# REGISTER BLUEPRINTS
# ===============================
app.register_blueprint(auth_bp)
app.register_blueprint(consent_bp)

# ===============================
# MAIN ENTRY
# ===============================
if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)