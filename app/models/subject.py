from app import db
from datetime import datetime

class SubjectCatalog(db.Model):
    __tablename__ = 'subject_catalog'
    
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    abbreviation = db.Column(db.String(20), nullable=False)
    color_hex = db.Column(db.String(7), nullable=False, default='#6C5CE7')
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f'<Subject {self.code} - {self.full_name}>'