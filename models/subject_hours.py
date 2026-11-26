from app import db
from datetime import datetime


class SubjectHourBalance(db.Model):
    """Предоплаченные часы по предмету ученика. Между предметами не переносятся."""
    __tablename__ = 'subject_hour_balances'

    id = db.Column(db.Integer, primary_key=True)
    student_subject_id = db.Column(
        db.Integer,
        db.ForeignKey('student_subjects.id'),
        nullable=False,
        unique=True,
        index=True,
    )
    prepaid_hours = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    student_subject = db.relationship('StudentSubject', back_populates='hour_balance')
