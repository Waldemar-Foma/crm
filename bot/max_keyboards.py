"""
Совместимость: клавиатуры MAX переехали в app/services/max_keyboards.py.

Почему: bot/__init__.py безусловно импортирует bot.bot -> telegram,
поэтому любой импорт чего-либо из пакета `bot` (даже листового модуля без
собственных зависимостей) тянет за собой python-telegram-bot/schedule.
app/routes/max_webhook.py — часть основного Flask-приложения и должна
подниматься без телеграм-бота, поэтому реальный код теперь живёт в
app/services/max_keyboards.py, а этот файл оставлен только как реэкспорт,
чтобы не ломать код, который мог успеть заимпортить его по старому пути.
"""
from app.services.max_keyboards import (
    get_confirm_bind_keyboard,
    get_ack_keyboard,
    get_ack_request_keyboard,
    get_approve_reject_keyboard,
    get_confirm_keyboard,
    get_invoice_keyboard,
    get_task_keyboard,
    get_help_keyboard,
)

__all__ = [
    'get_confirm_bind_keyboard',
    'get_ack_keyboard',
    'get_ack_request_keyboard',
    'get_approve_reject_keyboard',
    'get_confirm_keyboard',
    'get_invoice_keyboard',
    'get_task_keyboard',
    'get_help_keyboard',
]
