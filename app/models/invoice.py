from app import db
from app.models.enums import InvoiceStatus
from datetime import datetime
from decimal import Decimal

class Invoice(db.Model):
    __tablename__ = 'invoices'
    
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('students.id'), nullable=False)
    tutor_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    status = db.Column(db.String(20), default=InvoiceStatus.CREATED.value)
    total_hours = db.Column(db.Numeric(10, 2), nullable=False)
    total_amount = db.Column(db.Integer, nullable=False)  # ₽

    payment = db.relationship('Payment', back_populates='invoice', uselist=False)
    
    payment_url = db.Column(db.String(500), nullable=True)
    payment_id = db.Column(db.String(100), nullable=True)
    expires_at = db.Column(db.DateTime, nullable=False)
    
    paid_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)
    
    # Relations
    student = db.relationship('Student', back_populates='invoices')
    tutor = db.relationship('User', foreign_keys=[tutor_id])
    items = db.relationship('InvoiceItem', back_populates='invoice', lazy='dynamic')
    
    def __repr__(self):
        return f'<Invoice {self.id} - {self.status}>'

class InvoiceItem(db.Model):
    __tablename__ = 'invoice_items'
    
    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey('invoices.id'), nullable=False)
    student_subject_id = db.Column(db.Integer, db.ForeignKey('student_subjects.id'), nullable=False)
    hours = db.Column(db.Numeric(10, 2), nullable=False)
    price_per_hour = db.Column(db.Integer, nullable=False)  # Цена клиента на момент выставления
    
    # Relations
    invoice = db.relationship('Invoice', back_populates='items')
    student_subject = db.relationship('StudentSubject', back_populates='invoices')