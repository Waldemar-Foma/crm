"""
Клавиатуры для MAX-бота.

Аналог bot/keyboards.py (Telegram), но в формате кнопок MAX Bot API:
каждая кнопка — словарь {"type": "callback", "text": ..., "payload": ...},
а сама клавиатура — список рядов (список списков кнопок).

payload кнопки == тому, что придёт в update.callback.payload на вебхук,
поэтому здесь используются ровно те же callback_data-строки, что и в
телеграм-версии (approve_request_<id>, ack_<id> и т.д.) — это позволяет
переиспользовать общую логику разбора callback'ов в max_webhook.py.
"""


def _callback_button(text: str, payload: str) -> dict:
    return {"type": "callback", "text": text, "payload": payload}


def get_confirm_bind_keyboard(user_id, email=None):
    """Клавиатура для подтверждения привязки"""
    payload_suffix = f"_{email}" if email else ""
    return [
        [_callback_button("[✓] Подтвердить привязку", f"confirm_bind_{user_id}{payload_suffix}")],
        [_callback_button("[✘] Отмена", f"cancel_bind_{user_id}")]
    ]


def get_ack_keyboard(notification_id):
    """Клавиатура для отметки ознакомления"""
    return [
        [_callback_button("[✓] Ознакомлен", f"ack_{notification_id}")]
    ]


def get_ack_request_keyboard(request_id):
    """Клавиатура для отметки ознакомления с запросом"""
    return [
        [_callback_button("[✓] Ознакомлен", f"ack_request_{request_id}")]
    ]


def get_approve_reject_keyboard(request_id):
    """Клавиатура для одобрения/отклонения запроса"""
    return [
        [
            _callback_button("[✔] Одобрить", f"approve_request_{request_id}"),
            _callback_button("[✘] Отклонить", f"reject_request_{request_id}")
        ],
        [
            _callback_button("[◈] Посмотреть", f"view_request_{request_id}")
        ]
    ]


def get_confirm_keyboard(lesson_id):
    """Клавиатура для подтверждения занятия"""
    return [
        [_callback_button("[✓] Подтвердить", f"confirm_{lesson_id}")]
    ]


def get_invoice_keyboard(invoice_id):
    """Клавиатура для счетов"""
    return [
        [_callback_button("[₽] Открыть", f"view_invoice_{invoice_id}")]
    ]


def get_task_keyboard(task_id):
    """Клавиатура для задач"""
    return [
        [_callback_button("[◈] Посмотреть", f"view_task_{task_id}")]
    ]


def get_help_keyboard():
    """Клавиатура для помощи"""
    return [
        [_callback_button("[◈] Команды", "help_commands")],
        [_callback_button("[◈] Уведомления", "help_notifications")]
    ]
