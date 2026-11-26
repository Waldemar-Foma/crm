from app import db
from app.models.enums import WorkType
from datetime import datetime 

class RateCard(db.Model):
    __tablename__ = 'rate_cards'
    
    id = db.Column(db.Integer, primary_key=True)
    tutor_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    work_type = db.Column(db.String(20), nullable=False)  # WorkType или 'ANY'
    subject_id = db.Column(db.Integer, db.ForeignKey('subject_catalog.id'), nullable=True)  # NULL = ANY
    rate = db.Column(db.Integer, nullable=False)  # ₽/час
    position = db.Column(db.Integer, nullable=False)  # Порядок (приоритет)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)
    
    # Relations
    tutor = db.relationship('User', foreign_keys=[tutor_id])
    subject = db.relationship('SubjectCatalog', foreign_keys=[subject_id])
    
    def __repr__(self):
        return f'<RateCard tutor={self.tutor_id} work={self.work_type} subject={self.subject_id} rate={self.rate}>'