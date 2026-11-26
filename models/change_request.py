from app import db
from datetime import datetime

class ChangeRequest(db.Model):
    __tablename__ = 'change_requests'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    manager_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    field_name = db.Column(db.String(50), nullable=False)
    field_name_ru = db.Column(db.String(50), nullable=True) 
    current_value = db.Column(db.String(200), nullable=True)
    requested_value = db.Column(db.String(200), nullable=False)
    reason = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(20), default='pending')
    reviewed_at = db.Column(db.DateTime, nullable=True)
    review_comment = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    task_id = db.Column(db.Integer, db.ForeignKey('tasks.id'), nullable=True)
    
    user = db.relationship('User', foreign_keys=[user_id], back_populates='change_requests')
    manager = db.relationship('User', foreign_keys=[manager_id], back_populates='managed_requests')
    task = db.relationship('Task', foreign_keys=[task_id])
    
    def __repr__(self):
        return f'<ChangeRequest {self.id} - {self.field_name}>'