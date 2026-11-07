from app import db
from app.models import SystemSettings
from app.constants import PlatformConstants

class SettingsService:
    
    @staticmethod
    def get_constant(name, default=None):
        """Получить константу платформы"""
        setting = SystemSettings.query.filter_by(key=name).first()
        if setting:
            return setting.value
        return getattr(PlatformConstants, name, default)
    
    @staticmethod
    def set_constant(name, value):
        """Установить константу платформы"""
        setting = SystemSettings.query.filter_by(key=name).first()
        if setting:
            setting.value = str(value)
        else:
            setting = SystemSettings(key=name, value=str(value))
            db.session.add(setting)
        db.session.commit()
    
    @staticmethod
    def get_tax():
        """Получить налог (вводится вручную)"""
        return SystemSettings.get_int('tax', 0)
    
    @staticmethod
    def set_tax(amount):
        """Установить налог"""
        SystemSettings.set('tax', amount)