from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()

class QAConfig(db.Model):
    __tablename__ = "qa_configs"

    id = db.Column(db.Integer, primary_key=True)
    db_name = db.Column(db.String(200), nullable=False)        # Database (required)
    schema_name = db.Column(db.String(200), nullable=True)     # Schema
    fabric = db.Column(db.String(200), nullable=True)          # Fabric
    ta = db.Column(db.String(200), nullable=True)              # TA field
    email = db.Column(db.String(200), nullable=False)          # Email (required)
    status = db.Column(db.String(100), nullable=True, default="")  # Status left blank initially
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<QAConfig {self.db_name}.{self.schema_name} ({self.id})>"
