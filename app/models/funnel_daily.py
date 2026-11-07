from app import db
from datetime import datetime, date

class FunnelDaily(db.Model):
    __tablename__ = 'funnel_daily'
    
    id = db.Column(db.Integer, primary_key=True)
    manager_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    date = db.Column(db.Date, nullable=False, default=date.today)
    
    responses = db.Column(db.Integer, default=0)
    read = db.Column(db.Integer, default=0)
    answered = db.Column(db.Integer, default=0)
    costs = db.Column(db.Integer, default=0)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)
    
    # Relations
    manager = db.relationship('User', foreign_keys=[manager_id])
    
    def __repr__(self):
        return f'<FunnelDaily {self.date} - manager={self.manager_id}>'