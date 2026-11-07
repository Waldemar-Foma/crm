# app/templatetags/formatters.py

def format_money(value):
    """Форматировать сумму: 49250 → '49 250 ₽'"""
    if value is None:
        return '—'
    
    try:
        value = float(value)
    except (TypeError, ValueError):
        return '—'
    
    # Форматируем с пробелами для тысяч
    formatted = f"{value:,.0f}".replace(',', ' ')
    
    # Добавляем знак рубля
    return f"{formatted} ₽"

def format_money_with_sign(value):
    """Форматировать сумму со знаком: -49250 → '−49 250 ₽'"""
    if value is None:
        return '—'
    
    try:
        value = float(value)
    except (TypeError, ValueError):
        return '—'
    
    # Определяем знак
    if value < 0:
        sign = '−'
        abs_value = abs(value)
    else:
        sign = ''
        abs_value = value
    
    # Форматируем с пробелами
    formatted = f"{abs_value:,.0f}".replace(',', ' ')
    
    return f"{sign}{formatted} ₽"

def format_hours(value):
    """Форматировать часы: 1.5 → '1,5 ч'"""
    if value is None:
        return '—'
    
    try:
        value = float(value)
    except (TypeError, ValueError):
        return '—'
    
    # Форматируем с запятой для дробей
    formatted = f"{value:.1f}".replace('.', ',')
    
    return f"{formatted} ч"

def format_percent(value):
    """Форматировать процент: 55.5 → '55,5%'"""
    if value is None:
        return '—'
    
    try:
        value = float(value)
    except (TypeError, ValueError):
        return '—'
    
    # Форматируем с запятой
    formatted = f"{value:.1f}".replace('.', ',')
    
    return f"{formatted}%"

def format_date_short(value):
    """Форматировать дату: 2026-08-30 → '30.08.26'"""
    if value is None:
        return '—'
    
    if isinstance(value, str):
        try:
            from datetime import datetime
            value = datetime.strptime(value, '%Y-%m-%d')
        except:
            return value
    
    return value.strftime('%d.%m.%y')

def format_datetime_short(value):
    """Форматировать дату и время: 2026-08-30 15:38 → '30.08.26 15:38'"""
    if value is None:
        return '—'
    
    return value.strftime('%d.%m.%y %H:%M')

def format_date_long(value):
    """Форматировать дату: 2026-08-30 → '30 августа 2026'"""
    if value is None:
        return '—'
    
    months = [
        'января', 'февраля', 'марта', 'апреля', 'мая', 'июня',
        'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря'
    ]
    
    return f"{value.day} {months[value.month-1]} {value.year}"

def register_filters(app):
    """Зарегистрировать фильтры в приложении"""
    app.jinja_env.filters['money'] = format_money
    app.jinja_env.filters['money_sign'] = format_money_with_sign
    app.jinja_env.filters['hours'] = format_hours
    app.jinja_env.filters['percent'] = format_percent
    app.jinja_env.filters['date_short'] = format_date_short
    app.jinja_env.filters['datetime_short'] = format_datetime_short
    app.jinja_env.filters['date_long'] = format_date_long