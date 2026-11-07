from app import db
from datetime import datetime

class SystemSettings(db.Model):
    __tablename__ = 'system_settings'
    
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(50), unique=True, nullable=False)
    value = db.Column(db.Text, nullable=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    @staticmethod
    def get(key, default=None):
        """Получить значение настройки"""
        setting = SystemSettings.query.filter_by(key=key).first()
        if setting:
            return setting.value
        return default
    
    @staticmethod
    def get_int(key, default=0):
        """Получить значение настройки как число"""
        value = SystemSettings.get(key, str(default))
        try:
            return int(value)
        except (ValueError, TypeError):
            return default
    
    @staticmethod
    def set(key, value):
        """Установить значение настройки"""
        setting = SystemSettings.query.filter_by(key=key).first()
        if setting:
            setting.value = str(value)
        else:
            setting = SystemSettings(key=key, value=str(value))
            db.session.add(setting)
        db.session.commit()
    
    def __repr__(self):
        return f'<SystemSettings {self.key}={self.value}>'