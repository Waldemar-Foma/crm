from app import db
from datetime import datetime


class TutorSubject(db.Model):
    __tablename__ = 'tutor_subjects'

    id = db.Column(db.Integer, primary_key=True)

    tutor_id = db.Column(
        db.Integer,
        db.ForeignKey('users.id', ondelete='CASCADE'),
        nullable=False,
        index=True
    )
    subject_id = db.Column(
        db.Integer,
        db.ForeignKey('subject_catalog.id', ondelete='CASCADE'),
        nullable=False,
        index=True
    )

    is_primary = db.Column(db.Boolean, default=False, nullable=False)
    hourly_rate = db.Column(db.Integer, nullable=True)  # базовая ставка по предмету

    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    # Relations
    tutor = db.relationship('User', back_populates='tutor_subjects')
    subject = db.relationship('SubjectCatalog')

    __table_args__ = (
        db.UniqueConstraint('tutor_id', 'subject_id', name='uq_tutor_subject'),
    )

    def __repr__(self):
        return f'<TutorSubject tutor={self.tutor_id} subject={self.subject_id} primary={self.is_primary}>'
