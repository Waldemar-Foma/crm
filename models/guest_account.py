from app import db
from datetime import datetime

class GuestAccount(db.Model):
    __tablename__ = 'guest_accounts'
    
    id = db.Column(db.Integer, primary_key=True)
    messenger = db.Column(db.String(20), nullable=False)
    messenger_id = db.Column(db.String(100), nullable=True)
    timezone = db.Column(db.String(50), default='Europe/Moscow')
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relations
    student = db.relationship('Student', back_populates='guest_account', uselist=False)
    # Добавляем overlaps для устранения конфликта
    user = db.relationship(
        'User', 
        foreign_keys=[user_id], 
        back_populates='guest_accounts',
        overlaps="guest_account,user_guest"
    )
    
    def __repr__(self):
        return f'<GuestAccount id={self.id} messenger={self.messenger}>'