from app import db
from datetime import datetime


class DocumentAcceptanceLog(db.Model):
    __tablename__ = 'document_acceptance_logs'

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('students.id'), nullable=True, index=True)
    lead_id = db.Column(db.Integer, db.ForeignKey('leads.id'), nullable=True, index=True)
    guest_identifier = db.Column(db.String(100), nullable=True)

    document_type = db.Column(db.String(50), nullable=False)
    document_version = db.Column(db.String(20), default='1.0', nullable=False)

    client_name = db.Column(db.String(150), nullable=False)
    ip_address = db.Column(db.String(50), nullable=False)
    user_agent = db.Column(db.Text, nullable=False)
    accepted_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    # Relations
    student = db.relationship('Student', back_populates='document_acceptances')   # ✅
    lead = db.relationship('Lead', back_populates='document_acceptances')         # ✅

    def __repr__(self):
        return f'<DocumentAcceptanceLog {self.document_type} v{self.document_version}>'