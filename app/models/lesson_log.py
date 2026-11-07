from app import db
from datetime import datetime


class LessonLog(db.Model):
    __tablename__ = 'lesson_logs'

    id = db.Column(db.Integer, primary_key=True)
    lesson_id = db.Column(db.Integer, db.ForeignKey('lessons.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    action = db.Column(db.String(30), nullable=False) 
    old_value = db.Column(db.Text, nullable=True)     
    new_value = db.Column(db.Text, nullable=True)     
    reason = db.Column(db.Text, nullable=True)        
    comment = db.Column(db.Text, nullable=True)       

    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    lesson = db.relationship('Lesson', backref='logs')
    user = db.relationship('User', foreign_keys=[user_id])

    def __repr__(self):
        return f'<LessonLog {self.action} lesson={self.lesson_id} by={self.user_id}>'