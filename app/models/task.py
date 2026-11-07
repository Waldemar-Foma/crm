from app import db
from app.models.enums import TaskStatus
from datetime import datetime

class Task(db.Model):
    __tablename__ = 'tasks'
    
    id = db.Column(db.Integer, primary_key=True)
    from_user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    to_user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(50), default=TaskStatus.ISSUED.value)
    due_date = db.Column(db.DateTime, nullable=True)
    submitted_report = db.Column(db.Text, nullable=True)
    submitted_at = db.Column(db.DateTime, nullable=True)
    done_at = db.Column(db.DateTime, nullable=True)
    review_comment = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)
    notification_id = db.Column(db.Integer, db.ForeignKey('notifications.id'), nullable=True)
    
    # Relations
    from_user = db.relationship('User', foreign_keys=[from_user_id], backref='tasks_given')
    to_user = db.relationship('User', foreign_keys=[to_user_id], backref='tasks_received')
    
    def __repr__(self):
        return f'<Task {self.id} - {self.title}>'