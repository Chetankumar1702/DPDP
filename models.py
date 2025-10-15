from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


# ==============================
# USER TABLE
# ==============================
class User1(db.Model):
    __tablename__ = 'user1'
    user_id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(15), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    otp_code = db.Column(db.String(6), nullable=True)
    otp_expiry = db.Column(db.DateTime, nullable=True)
    status = db.Column(db.String(20), default="pending")  # pending / active
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    consents = db.relationship("ConsentArtifact", backref="user1", lazy=True)

    # Password helpers
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class ConsentPurpose(db.Model):
    __tablename__ = "consent_purpose"
    id = db.Column(db.Integer, primary_key=True)
    purpose_code = db.Column(db.String(50), unique=True)  # e.g. "account_creation"
    title = db.Column(db.String(100))
    description = db.Column(db.Text)
    mandatory = db.Column(db.Boolean, default=False)



# ==============================
# CONSENT ARTIFACT TABLE
# ==============================
class ConsentArtifact(db.Model):
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.Integer, db.ForeignKey('user1.user_id')) 
    purpose = db.Column(db.String(50))
    granted = db.Column(db.Boolean)
    method = db.Column(db.String(20), default="ui")
    language = db.Column(db.String(10), default="en")
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(20), default="active")  # active / withdrawn / expired

class ConsentAuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    artifact_id = db.Column(db.String(36))
    action = db.Column(db.String(50))     # grant / withdraw / update / validate
    initiator = db.Column(db.String(50))  # user / df / system
    ip = db.Column(db.String(50))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(20), default="active")