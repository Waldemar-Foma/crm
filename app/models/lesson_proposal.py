from datetime import datetime

from app import db


class LessonProposal(db.Model):
    """Предложение занятия на один календарный месяц. Руководитель принимает его в расписание."""

    __tablename__ = 'lesson_proposals'

    id = db.Column(db.Integer, primary_key=True)
    tutor_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    student_subject_id = db.Column(
        db.Integer, db.ForeignKey('student_subjects.id'), nullable=False, index=True,
    )
    scheduled_at = db.Column(db.DateTime, nullable=False, index=True)
    duration_hours = db.Column(db.Numeric(4, 2), nullable=False, default=1)
    month_key = db.Column(db.String(7), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default='pending', index=True)
    is_trial = db.Column(db.Boolean, default=False)
    meeting_link = db.Column(db.String(500), nullable=True)
    comment = db.Column(db.String(500), nullable=True)
    lesson_id = db.Column(db.Integer, db.ForeignKey('lessons.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    tutor = db.relationship('User', foreign_keys=[tutor_id])
    student_subject = db.relationship('StudentSubject')
