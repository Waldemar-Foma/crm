from datetime import datetime, timezone, timedelta
from typing import Optional, Union
import pytz


class DateTimeUtils:
    DEFAULT_TIMEZONE = 'Europe/Moscow'
    
    @staticmethod
    def now() -> datetime:
        """Текущее время в UTC."""
        return datetime.now(timezone.utc)
    
    @staticmethod
    def utcnow() -> datetime:
        """Алиас для now()."""
        return DateTimeUtils.now()
    
    @staticmethod
    def parse_iso(value: Union[str, datetime, None]) -> Optional[datetime]:
        if value is None:
            return None
        
        if isinstance(value, datetime):
            return value
        
        if not isinstance(value, str):
            return None
        
        value = value.strip()
        if not value:
            return None
        
        # Заменяем 'Z' на '+00:00' для корректного парсинга
        if value.endswith('Z'):
            value = value.replace('Z', '+00:00')
        
        # Если нет часового пояса, добавляем UTC
        if '+' not in value and '-' not in value[10:]:
            value = value + '+00:00'
        
        try:
            return datetime.fromisoformat(value)
        except (ValueError, TypeError):
            # Пробуем другие форматы
            for fmt in ['%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S', '%Y-%m-%d']:
                try:
                    dt = datetime.strptime(value, fmt)
                    return dt.replace(tzinfo=timezone.utc)
                except ValueError:
                    continue
            return None
    
    @staticmethod
    def format_iso(dt: Optional[datetime], with_timezone: bool = True) -> str:
        """Форматирует datetime в ISO-строку."""
        if dt is None:
            return ''
        
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        
        if with_timezone:
            return dt.isoformat()
        else:
            return dt.strftime('%Y-%m-%d %H:%M:%S')
    
    @staticmethod
    def format_date(dt: Optional[datetime]) -> str:
        """Форматирует дату в формате ДД.ММ.ГГГГ."""
        if dt is None:
            return ''
        return dt.strftime('%d.%m.%Y')
    
    @staticmethod
    def format_datetime(dt: Optional[datetime]) -> str:
        """Форматирует дату и время в формате ДД.ММ.ГГГГ ЧЧ:ММ."""
        if dt is None:
            return ''
        return dt.strftime('%d.%m.%Y %H:%M')
    
    @staticmethod
    def format_time(dt: Optional[datetime]) -> str:
        """Форматирует время в формате ЧЧ:ММ."""
        if dt is None:
            return ''
        return dt.strftime('%H:%M')
    
    @staticmethod
    def viewer_timezone() -> str:
        """Пояс текущего пользователя. Вне запроса — Москва."""
        try:
            from flask_login import current_user
            tz = getattr(current_user, 'timezone', None)
            if tz:
                return tz
        except Exception:
            pass
        return DateTimeUtils.DEFAULT_TIMEZONE

    @staticmethod
    def utc_iso(dt: Optional[datetime]) -> str:
        """Наивный datetime в базе — это UTC. В JSON уходит с суффиксом Z."""
        if dt is None:
            return ''
        if dt.tzinfo is None:
            return dt.isoformat() + 'Z'
        return dt.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')

    @staticmethod
    def parse_wall(value, timezone_str: str = None) -> Optional[datetime]:
        """
        Время с экрана пользователя → наивный UTC.
        Строка с Z или смещением уже абсолютная. Без пояса — местное время timezone_str.
        """
        if value is None or value == '':
            return None
        if isinstance(value, datetime):
            dt = value
        else:
            text = str(value).strip().replace('Z', '+00:00')
            dt = datetime.fromisoformat(text)
        if dt.tzinfo is not None:
            return dt.astimezone(timezone.utc).replace(tzinfo=None)
        tz_name = timezone_str or DateTimeUtils.viewer_timezone()
        try:
            tz = pytz.timezone(tz_name)
        except (pytz.UnknownTimeZoneError, ValueError):
            tz = pytz.timezone(DateTimeUtils.DEFAULT_TIMEZONE)
        local = tz.localize(dt)
        return local.astimezone(pytz.UTC).replace(tzinfo=None)

    @staticmethod
    def to_user_timezone(dt: Optional[datetime], timezone_str: str = None) -> Optional[datetime]:
        """Конвертирует datetime в часовой пояс пользователя."""
        if dt is None:
            return None
        
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        
        tz_str = timezone_str or DateTimeUtils.DEFAULT_TIMEZONE
        
        try:
            tz = pytz.timezone(tz_str)
            return dt.astimezone(tz)
        except (pytz.UnknownTimeZoneError, ValueError):
            return dt
    
    @staticmethod
    def to_utc(dt: Optional[datetime]) -> Optional[datetime]:
        """Конвертирует datetime в UTC."""
        if dt is None:
            return None
        
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        
        return dt.astimezone(timezone.utc)
    
    @staticmethod
    def is_today(dt: Optional[datetime]) -> bool:
        """Проверяет, является ли дата сегодняшней."""
        if dt is None:
            return False
        
        now = DateTimeUtils.now()
        dt_utc = DateTimeUtils.to_utc(dt)
        return dt_utc.date() == now.date()
    
    @staticmethod
    def days_ago(days: int) -> datetime:
        """Возвращает дату N дней назад от текущего момента."""
        return DateTimeUtils.now() - timedelta(days=days)
    
    @staticmethod
    def hours_ago(hours: int) -> datetime:
        """Возвращает дату N часов назад от текущего момента."""
        return DateTimeUtils.now() - timedelta(hours=hours)
    
    @staticmethod
    def start_of_month(dt: Optional[datetime] = None) -> datetime:
        """Возвращает начало месяца."""
        if dt is None:
            dt = DateTimeUtils.now()
        return dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    
    @staticmethod
    def end_of_month(dt: Optional[datetime] = None) -> datetime:
        """Возвращает конец месяца."""
        if dt is None:
            dt = DateTimeUtils.now()
        if dt.month == 12:
            next_month = dt.replace(year=dt.year + 1, month=1, day=1)
        else:
            next_month = dt.replace(month=dt.month + 1, day=1)
        return next_month - timedelta(microseconds=1)
    
    @staticmethod
    def start_of_week(dt: Optional[datetime] = None) -> datetime:
        """Возвращает начало недели (понедельник)."""
        if dt is None:
            dt = DateTimeUtils.now()
        start = dt - timedelta(days=dt.weekday())
        return start.replace(hour=0, minute=0, second=0, microsecond=0)
    
    @staticmethod
    def end_of_week(dt: Optional[datetime] = None) -> datetime:
        """Возвращает конец недели (воскресенье)."""
        if dt is None:
            dt = DateTimeUtils.now()
        start = DateTimeUtils.start_of_week(dt)
        return start + timedelta(days=6, hours=23, minutes=59, seconds=59)
    
    @staticmethod
    def format_relative(dt: Optional[datetime]) -> str:
        """
        Форматирует время в человекочитаемый формат:
        - "только что"
        - "5 минут назад"
        - "2 часа назад"
        - "вчера"
        - "3 дня назад"
        - "01.01.2024"
        """
        if dt is None:
            return ''
        
        dt_utc = DateTimeUtils.to_utc(dt)
        now = DateTimeUtils.now()
        diff = now - dt_utc
        
        seconds = diff.total_seconds()
        
        if seconds < 60:
            return 'только что'
        if seconds < 3600:
            return f'{int(seconds // 60)} минут назад'
        if seconds < 86400:
            return f'{int(seconds // 3600)} часов назад'
        if seconds < 172800:
            return 'вчера'
        if seconds < 604800:
            return f'{int(seconds // 86400)} дней назад'
        
        return DateTimeUtils.format_date(dt_utc)


# Алиасы для удобства
parse_datetime = DateTimeUtils.parse_iso
format_datetime = DateTimeUtils.format_datetime
format_date = DateTimeUtils.format_date
utcnow = DateTimeUtils.utcnow
now = DateTimeUtils.now
to_user_tz = DateTimeUtils.to_user_timezone