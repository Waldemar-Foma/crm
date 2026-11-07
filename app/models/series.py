from app import db
from datetime import datetime

class Series(db.Model):
    __tablename__ = 'series'
    
    id = db.Column(db.Integer, primary_key=True)
    student_subject_id = db.Column(db.Integer, db.ForeignKey('student_subjects.id'), nullable=False)
    day_of_week = db.Column(db.Integer, nullable=False)  # 0=Пн, 6=Вс
    start_time = db.Column(db.String(20), nullable=False)  # "10:00"
    duration_hours = db.Column(db.Numeric(10, 2), default=1.0)
    end_date = db.Column(db.DateTime, nullable=True)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)
    
    # Relations
    student_subject = db.relationship('StudentSubject', back_populates='series')
    lessons = db.relationship('Lesson', back_populates='series', lazy='dynamic')
    
    def __repr__(self):
        return f'<Series id={self.id} day={self.day_of_week} time={self.start_time}>'