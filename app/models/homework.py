from app import db
from app.models.enums import HomeworkStatus
from datetime import datetime

class Homework(db.Model):
    __tablename__ = 'homework'
    
    id = db.Column(db.Integer, primary_key=True)
    lesson_id = db.Column(db.Integer, db.ForeignKey('lessons.id'), nullable=False)
    tutor_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey('students.id'), nullable=False)
    
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    attachments = db.Column(db.JSON, nullable=True)
    
    status = db.Column(db.String(20), default=HomeworkStatus.ISSUED.value)
    
    student_submission = db.Column(db.Text, nullable=True)
    student_attachments = db.Column(db.JSON, nullable=True)
    submitted_at = db.Column(db.DateTime, nullable=True)
    
    tutor_feedback = db.Column(db.Text, nullable=True)
    checked_at = db.Column(db.DateTime, nullable=True)
    
    deadline = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)
    
    # Relations
    lesson = db.relationship('Lesson')
    tutor = db.relationship('User', foreign_keys=[tutor_id])
    student = db.relationship('Student', foreign_keys=[student_id])
    
    def __repr__(self):
        return f'<Homework {self.id} - {self.title}>'