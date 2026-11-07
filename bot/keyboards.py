from telegram import InlineKeyboardButton, InlineKeyboardMarkup


def get_confirm_bind_keyboard(user_id, email):
    """Клавиатура для подтверждения привязки"""
    keyboard = [
        [InlineKeyboardButton("[✓] Подтвердить привязку", callback_data=f"confirm_bind_{user_id}_{email}")],
        [InlineKeyboardButton("[✘] Отмена", callback_data=f"cancel_bind_{user_id}")]
    ]
    return InlineKeyboardMarkup(keyboard)


def get_ack_keyboard(notification_id):
    """Клавиатура для отметки ознакомления (только символы)"""
    keyboard = [
        [InlineKeyboardButton("[✓] Ознакомлен", callback_data=f"ack_{notification_id}")]
    ]
    return InlineKeyboardMarkup(keyboard)


def get_ack_request_keyboard(request_id):
    """Клавиатура для отметки ознакомления с запросом (только символы)"""
    keyboard = [
        [InlineKeyboardButton("[✓] Ознакомлен", callback_data=f"ack_request_{request_id}")]
    ]
    return InlineKeyboardMarkup(keyboard)


def get_approve_reject_keyboard(request_id):
    """Клавиатура для одобрения/отклонения запроса (только символы)"""
    keyboard = [
        [
            InlineKeyboardButton("[✔] Одобрить", callback_data=f"approve_request_{request_id}"),
            InlineKeyboardButton("[✘] Отклонить", callback_data=f"reject_request_{request_id}")
        ],
        [
            InlineKeyboardButton("[◈] Посмотреть", callback_data=f"view_request_{request_id}")
        ]
    ]
    return InlineKeyboardMarkup(keyboard)


def get_confirm_keyboard(lesson_id):
    """Клавиатура для подтверждения занятия (только символы)"""
    keyboard = [
        [InlineKeyboardButton("[✓] Подтвердить", callback_data=f"confirm_{lesson_id}")]
    ]
    return InlineKeyboardMarkup(keyboard)


def get_invoice_keyboard(invoice_id):
    """Клавиатура для счетов (только символы)"""
    keyboard = [
        [InlineKeyboardButton("[₽] Оплатить", callback_data=f"view_invoice_{invoice_id}")]
    ]
    return InlineKeyboardMarkup(keyboard)


def get_task_keyboard(task_id):
    """Клавиатура для задач (только символы)"""
    keyboard = [
        [InlineKeyboardButton("[◈] Посмотреть", callback_data=f"view_task_{task_id}")]
    ]
    return InlineKeyboardMarkup(keyboard)


def get_help_keyboard():
    """Клавиатура для помощи (только символы)"""
    keyboard = [
        [InlineKeyboardButton("[◈] Команды", callback_data="help_commands")],
        [InlineKeyboardButton("[◈] Уведомления", callback_data="help_notifications")]
    ]
    return InlineKeyboardMarkup(keyboard)