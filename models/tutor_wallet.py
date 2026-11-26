from app import db
from datetime import datetime


class TutorWallet(db.Model):
    __tablename__ = 'tutor_wallets'

    id = db.Column(db.Integer, primary_key=True)
    tutor_id = db.Column(
        db.Integer,
        db.ForeignKey('users.id'),
        nullable=False,
        unique=True,
        index=True
    )

    frozen_balance = db.Column(db.Integer, default=0, nullable=False)
    available_balance = db.Column(db.Integer, default=0, nullable=False)
    total_withdrawn = db.Column(db.Integer, default=0, nullable=False)

    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False
    )

    # Relations
    tutor = db.relationship('User', back_populates='tutor_wallet')

    def __repr__(self):
        return (f'<TutorWallet tutor_id={self.tutor_id} '
                f'frozen={self.frozen_balance} available={self.available_balance}>')