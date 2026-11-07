import logging
from telegram import Update
from telegram.ext import ContextTypes
from app import db
from app.models import User, Notification, ChangeRequest, TelegramToken
from datetime import datetime
from bot.keyboards import (
    get_ack_keyboard,
    get_ack_request_keyboard,
    get_approve_reject_keyboard,
    get_confirm_keyboard,
    get_invoice_keyboard,
    get_task_keyboard,
    get_confirm_bind_keyboard
)

logger = logging.getLogger(__name__)

# Кастомные эмодзи
EMOJI_WAVE = '<tg-emoji emoji-id="5215638109068220476">🎆</tg-emoji>'
EMOJI_CHECK = '<tg-emoji emoji-id="5260726538302660868">✅</tg-emoji>'
EMOJI_CROSS = '<tg-emoji emoji-id="5260342697075416641">❌</tg-emoji>'
EMOJI_LIGHT = '<tg-emoji emoji-id="5258216851472654189">💡</tg-emoji>'
EMOJI_MONEY = '<tg-emoji emoji-id="5258204546391351475">💰</tg-emoji>'
EMOJI_BOLT = '<tg-emoji emoji-id="5323761960829862762">⚡️</tg-emoji>'
EMOJI_BELL = '<tg-emoji emoji-id="5260268501515377807">📣</tg-emoji>'
EMOJI_EDIT = '<tg-emoji emoji-id="5258331647358540449">✍️</tg-emoji>'
EMOJI_USER = '<tg-emoji emoji-id="5258011929993026890">👤</tg-emoji>'
EMOJI_EMAIL = '<tg-emoji emoji-id="5258507474729704350">©</tg-emoji>'
EMOJI_FIELD = '<tg-emoji emoji-id="5260687119092817530">🔄</tg-emoji>'
EMOJI_CURRENT = '<tg-emoji emoji-id="5258419835922030550">🕔</tg-emoji>'
EMOJI_COMMENT = '<tg-emoji emoji-id="5258215846450305872">💬</tg-emoji>'
EMOJI_ID = '<tg-emoji emoji-id="5258503720928288433">ℹ️</tg-emoji>'
EMOJI_CALENDAR = '<tg-emoji emoji-id="5258105663359294787">🗓</tg-emoji>'
EMOJI_ARROW = '<tg-emoji emoji-id="5258438568291576769">➡️</tg-emoji>'


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /start с поддержкой токенов (вместо email)"""
    app = context.bot_data.get('app')
    with app.app_context():
        user_id = str(update.effective_user.id)
        user = User.query.filter_by(telegram_id=user_id).first()
        
        logger.info(f"Start command from user {user_id}")
        logger.info(f"Context args: {context.args}")
        
        # Проверяем токен (deep link)
        if context.args:
            token = context.args[0]
            logger.info(f"Token received: {token[:8]}...")
            
            # Проверяем и потребляем токен
            target_user_id, error = TelegramToken.validate_and_consume(token)
            
            if error:
                await update.message.reply_text(
                    f"{EMOJI_CROSS} <b>Ошибка привязки</b>\n\n"
                    f"{error}\n\n"
                    f"Попробуйте снова через веб-интерфейс CRM.",
                    parse_mode='HTML'
                )
                return
            
            # Находим пользователя
            target_user = User.query.get(target_user_id)
            if not target_user:
                await update.message.reply_text(
                    f"{EMOJI_CROSS} Пользователь не найден в системе.\n\n"
                    f"Обратитесь в поддержку.",
                    parse_mode='HTML'
                )
                return
            
            # Проверяем, не привязан ли уже этот Telegram к другому аккаунту
            existing = User.query.filter_by(telegram_id=user_id).first()
            if existing and existing.id != target_user.id:
                await update.message.reply_text(
                    f"{EMOJI_CROSS} Этот Telegram уже привязан к другому аккаунту!\n\n"
                    f"Аккаунт: {existing.email}\n"
                    f"Имя: {existing.full_name}\n\n"
                    f"Если это не ваш аккаунт, обратитесь в поддержку.",
                    parse_mode='HTML'
                )
                return
            
            # Проверяем, не привязан ли уже целевой аккаунт
            if target_user.telegram_id:
                if target_user.telegram_id == user_id:
                    await update.message.reply_text(
                        f"{EMOJI_CHECK} Ваш аккаунт уже привязан!\n\n"
                        f"Имя: {target_user.full_name}\n"
                        f"Почта: {target_user.email}\n"
                        f"Роль: {target_user.role}",
                        parse_mode='HTML'
                    )
                else:
                    await update.message.reply_text(
                        f"{EMOJI_CROSS} Аккаунт {target_user.email} уже привязан к другому Telegram.\n\n"
                        f"Если это вы, сначала отвяжите старый аккаунт в веб-интерфейсе.",
                        parse_mode='HTML'
                    )
                return
            
            # Всё ок - привязываем!
            target_user.telegram_id = user_id
            if update.effective_user.username:
                target_user.telegram_username = update.effective_user.username
            else:
                # Если username не задан, используем имя пользователя
                target_user.telegram_username = update.effective_user.full_name or f"user_{user_id}"
            target_user.telegram_notifications = True
            db.session.commit()
            
            await update.message.reply_text(
                f"{EMOJI_CHECK} <b>Привязка успешно выполнена!</b>\n\n"
                f"Telegram привязан к аккаунту:\n"
                f"{EMOJI_USER} {target_user.full_name}\n"
                f"{EMOJI_EMAIL} {target_user.email}\n\n"
                f"Теперь вы будете получать уведомления в Telegram.\n\n"
                f"Команды:\n"
                f"/help - список команд\n"
                f"/notify_on - включить уведомления\n"
                f"/stop - отключить уведомления",
                parse_mode='HTML'
            )
            return
        
        # Обычный /start (без токена)
        if user:
            status = "включены" if user.telegram_notifications else "отключены"
            await update.message.reply_text(
                f"{EMOJI_WAVE} Привет, {user.full_name}!\n"
                f"{EMOJI_CHECK} Аккаунт привязан\n"
                f"{EMOJI_BELL} Уведомления: {status}\n\n"
                f"Команды:\n"
                f"/help - список команд\n"
                f"/notify_on - включить уведомления\n"
                f"/stop - отключить уведомления",
                parse_mode='HTML'
            )
        else:
            await update.message.reply_text(
                f"{EMOJI_WAVE} Добро пожаловать в TutorDesk!\n\n"
                f"Для привязки аккаунта:\n"
                f"1. В веб-интерфейсе нажмите «Подключить Telegram»\n"
                f"2. Перейдите по ссылке в Telegram\n"
                f"3. Нажмите «Запустить»\n\n"
                f"Команды:\n"
                f"/help - список команд",
                parse_mode='HTML'
            )

async def bind(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /bind - привязка аккаунта"""
    app = context.bot_data.get('app')
    with app.app_context():
        if not context.args:
            await update.message.reply_text(
                "Укажите логин:\n"
                "/bind user@example.com"
            )
            return
        
        login = context.args[0]
        user = User.query.filter_by(email=login).first()
        
        if not user:
            await update.message.reply_text(
                f"Пользователь с {login} не найден"
            )
            return
        
        # Проверяем, есть ли уже привязка у этого пользователя
        if user.telegram_id:
            if user.telegram_id == str(update.effective_user.id):
                await update.message.reply_text(
                    f"{EMOJI_CHECK} Ваш аккаунт уже привязан к этому Telegram!\n\n"
                    f"Имя: {user.full_name}\n"
                    f"Почта: {user.email}\n"
                    f"Роль: {user.role}\n\n"
                    f"Чтобы отключить уведомления: /stop",
                    parse_mode='HTML'
                )
            else:
                await update.message.reply_text(
                    f"{EMOJI_CROSS} К этому аккаунту уже привязан другой Telegram!\n\n"
                    f"Если это вы, сначала отвяжите старый аккаунт через веб-интерфейс.",
                    parse_mode='HTML'
                )
            return
        
        # Проверяем, не привязан ли этот Telegram к другому аккаунту
        existing = User.query.filter_by(telegram_id=str(update.effective_user.id)).first()
        if existing and existing.id != user.id:
            await update.message.reply_text(
                f"{EMOJI_CROSS} Этот Telegram уже привязан к другому аккаунту!\n\n"
                f"Аккаунт: {existing.email}\n"
                f"Имя: {existing.full_name}\n\n"
                f"Если это не ваш аккаунт, обратитесь в поддержку.",
                parse_mode='HTML'
            )
            return
        
        # Привязываем
        user.telegram_id = str(update.effective_user.id)
        user.telegram_username = update.effective_user.username
        user.telegram_notifications = True
        db.session.commit()
        
        reply_markup = get_ack_keyboard(0)
        
        await update.message.reply_text(
            f"{EMOJI_CHECK} Аккаунт привязан!\n\n"
            f"Имя: {user.full_name}\n"
            f"Почта: {user.email}\n"
            f"Роль: {user.role}",
            reply_markup=reply_markup,
            parse_mode='HTML'
        )


async def notify_on(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /notify_on - включить уведомления"""
    app = context.bot_data.get('app')
    with app.app_context():
        user = User.query.filter_by(telegram_id=str(update.effective_user.id)).first()
        
        if not user:
            await update.message.reply_text(
                "Аккаунт не привязан\n"
                "Используйте /bind user@example.com"
            )
            return
        
        user.telegram_notifications = True
        db.session.commit()
        
        await update.message.reply_text(
            f"{EMOJI_CHECK} Уведомления включены!\n\n"
            f"Теперь вы будете получать уведомления о:\n"
            f"• Занятиях (за 30 и 5 минут)\n"
            f"• Счетах\n"
            f"• Задачах\n"
            f"• Заявках на изменение данных",
            parse_mode='HTML'
        )


async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /stop - отключить уведомления"""
    app = context.bot_data.get('app')
    with app.app_context():
        user = User.query.filter_by(telegram_id=str(update.effective_user.id)).first()
        if user:
            user.telegram_notifications = False
            db.session.commit()
            await update.message.reply_text(
                f"{EMOJI_CROSS} Уведомления отключены\n\n"
                "Чтобы включить снова: /notify_on",
                parse_mode='HTML'
            )
        else:
            await update.message.reply_text(
                "Аккаунт не привязан\n"
                "Используйте /bind user@example.com"
            )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /help"""
    await update.message.reply_text(
        f"{EMOJI_LIGHT} Команды TutorDesk\n\n"
        "/start - Начать работу\n"
        "/bind логин - Привязать аккаунт\n"
        "/notify_on - Включить уведомления\n"
        "/stop - Отключить уведомления\n"
        "/status - Статус привязки\n"
        "/help - Помощь\n\n"
        f"{EMOJI_BELL} Уведомления:\n"
        "• Занятия за 30 и 5 минут\n"
        "• Счета (создание/оплата)\n"
        "• Задачи (назначение/дедлайн)\n"
        "• Заявки (новые/изменения)\n"
        "• Запросы на изменение данных",
        parse_mode='HTML'
    )


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /status - статус привязки"""
    app = context.bot_data.get('app')
    with app.app_context():
        user = User.query.filter_by(telegram_id=str(update.effective_user.id)).first()
        
        if user:
            await update.message.reply_text(
                f"{EMOJI_WAVE} Статус\n\n"
                f"Имя: {user.full_name}\n"
                f"Почта: {user.email}\n"
                f"Роль: {user.role}\n"
                f"Уведомления: {'Включены' if user.telegram_notifications else 'Отключены'}",
                parse_mode='HTML'
            )
        else:
            await update.message.reply_text(
                "Аккаунт не привязан\n"
                "Используйте /bind user@example.com"
            )


async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка кнопок"""
    query = update.callback_query
    await query.answer()
    
    logger.info(f"Callback received: {query.data}")
    
    app = context.bot_data.get('app')
    with app.app_context():
        data = query.data
        user_id = str(update.effective_user.id)
        user = User.query.filter_by(telegram_id=user_id).first()
        
        # ============================================
        # ПОДТВЕРЖДЕНИЕ ПРИВЯЗКИ (confirm_bind_)
        # Допускается вызов до того, как user.telegram_id привязан в БД
        # ============================================
        if data.startswith('confirm_bind_'):
            parts = data.split('_')
            target_user_id = int(parts[2])
            email = parts[3] if len(parts) > 3 else None
            
            logger.info(f"Confirm bind for user_id {target_user_id}, email {email}")
            
            target_user = User.query.get(target_user_id)
            if not target_user:
                await query.edit_message_text("Пользователь не найден")
                return
            
            # Устанавливаем привязку Telegram ID и Username
            target_user.telegram_id = user_id
            if update.effective_user.username:
                target_user.telegram_username = update.effective_user.username
            target_user.telegram_notifications = True
            db.session.commit()
            
            await query.edit_message_text(
                f"{EMOJI_CHECK} <b>Привязка подтверждена!</b>\n\n"
                f"Telegram успешно привязан к аккаунту:\n"
                f"{EMOJI_USER} {target_user.full_name}\n"
                f"{EMOJI_EMAIL} {target_user.email}\n\n"
                f"Теперь вы будете получать уведомления в Telegram.",
                parse_mode='HTML'
            )
            return

        # ============================================
        # ОТМЕНА ПРИВЯЗКИ (cancel_bind_)
        # ============================================
        elif data.startswith('cancel_bind_'):
            target_user_id = int(data.split('_')[2])
            target_user = User.query.get(target_user_id)
            if target_user:
                target_user.telegram_username = None
                db.session.commit()
            
            await query.edit_message_text(
                f"{EMOJI_CROSS} Привязка отменена",
                parse_mode='HTML'
            )
            return

        # Проверка привязки аккаунта для остальных команд
        if not user:
            await query.edit_message_text("Аккаунт не привязан")
            return
        
        # ============================================
        # ВКЛЮЧИТЬ УВЕДОМЛЕНИЯ
        # ============================================
        if data == "enable_notif":
            user.telegram_notifications = True
            db.session.commit()
            await query.edit_message_text(f"{EMOJI_CHECK} Уведомления включены!", parse_mode='HTML')
        
        # ============================================
        # ОЗНАКОМЛЕН С УВЕДОМЛЕНИЕМ (ack_)
        # ============================================
        elif data.startswith('ack_') and not data.startswith('ack_request_'):
            notif_id = int(data.split('_')[1])
            notif = Notification.query.get(notif_id)
            if notif and notif.user_id == user.id:
                notif.is_read = True
                db.session.commit()
                await query.edit_message_text(f"{EMOJI_CHECK} Ознакомлен", parse_mode='HTML')
            else:
                await query.edit_message_text("Уведомление не найдено")
        
        # ============================================
        # ОЗНАКОМЛЕН С ЗАПРОСОМ (ack_request_)
        # ============================================
        elif data.startswith('ack_request_'):
            request_id = int(data.split('_')[2])
            change_request = ChangeRequest.query.get(request_id)
            if change_request:
                await query.edit_message_text(
                    f"{EMOJI_CHECK} Вы ознакомлены с запросом #{request_id}",
                    parse_mode='HTML'
                )
            else:
                await query.edit_message_text("Запрос не найден")
        
        # ============================================
        # ОДОБРИТЬ ЗАПРОС (approve_request_)
        # ============================================
        elif data.startswith('approve_request_'):
            logger.info(f"Approving request: {data}")
            request_id = int(data.split('_')[2])
            change_request = ChangeRequest.query.get(request_id)
            
            if not change_request:
                await query.edit_message_text(f"Запрос #{request_id} не найден")
                return
            
            if change_request.status != 'pending':
                await query.edit_message_text(f"Запрос уже {change_request.status}")
                return
            
            target_user = User.query.get(change_request.user_id)
            if not target_user:
                await query.edit_message_text("Пользователь не найден")
                return
            
            field_name = change_request.field_name
            requested_value = change_request.requested_value
            
            if hasattr(target_user, field_name):
                if field_name in ['grade']:
                    setattr(target_user, field_name, int(requested_value) if requested_value else None)
                else:
                    setattr(target_user, field_name, requested_value)
            
            change_request.status = 'approved'
            change_request.reviewed_at = datetime.utcnow()
            db.session.commit()
            
            await query.edit_message_text(
                f"{EMOJI_CHECK} Запрос #{request_id} одобрен!\n\n"
                f"Пользователь: {target_user.full_name}\n"
                f"Поле: {change_request.field_name_ru}\n"
                f"Новое значение: {requested_value}",
                parse_mode='HTML'
            )
            
            # Уведомляем ученика
            if target_user and target_user.telegram_id and target_user.telegram_notifications:
                from app.services.telegram_service import send_telegram_message_sync
                reply_markup = get_ack_request_keyboard(change_request.id)
                send_telegram_message_sync(
                    target_user.telegram_id,
                    f"{EMOJI_CHECK} Ваш запрос одобрен!\n\n"
                    f"Поле: {change_request.field_name_ru}\n"
                    f"Новое значение: {requested_value}\n\n"
                    f"Запрос #{change_request.id}",
                    reply_markup,
                    parse_mode='HTML'
                )
        
        # ============================================
        # ОТКЛОНИТЬ ЗАПРОС (reject_request_)
        # ============================================
        elif data.startswith('reject_request_'):
            logger.info(f"Rejecting request: {data}")
            request_id = int(data.split('_')[2])
            change_request = ChangeRequest.query.get(request_id)
            
            if not change_request:
                await query.edit_message_text(f"Запрос #{request_id} не найден")
                return
            
            if change_request.status != 'pending':
                await query.edit_message_text(f"Запрос уже {change_request.status}")
                return
            
            change_request.status = 'rejected'
            change_request.reviewed_at = datetime.utcnow()
            db.session.commit()
            
            await query.edit_message_text(
                f"{EMOJI_CROSS} Запрос #{request_id} отклонён",
                parse_mode='HTML'
            )
            
            # Уведомляем ученика
            target_user = User.query.get(change_request.user_id)
            if target_user and target_user.telegram_id and target_user.telegram_notifications:
                from app.services.telegram_service import send_telegram_message_sync
                reply_markup = get_ack_request_keyboard(change_request.id)
                send_telegram_message_sync(
                    target_user.telegram_id,
                    f"{EMOJI_CROSS} Ваш запрос отклонён\n\n"
                    f"Поле: {change_request.field_name_ru}\n"
                    f"Причина: {change_request.review_comment or 'Не указана'}\n\n"
                    f"Запрос #{change_request.id}",
                    reply_markup,
                    parse_mode='HTML'
                )
        
        # ============================================
        # ПОСМОТРЕТЬ ЗАПРОС (view_request_)
        # ============================================
        elif data.startswith('view_request_'):
            request_id = int(data.split('_')[2])
            change_request = ChangeRequest.query.get(request_id)
            
            if not change_request:
                await query.edit_message_text(f"Запрос #{request_id} не найден")
                return
            
            status_map = {
                'pending': 'На рассмотрении',
                'approved': 'Одобрен',
                'rejected': 'Отклонён'
            }
            
            await query.edit_message_text(
                f"{EMOJI_WAVE} Запрос #{request_id}\n\n"
                f"{EMOJI_USER} Пользователь: {change_request.user.full_name}\n"
                f"{EMOJI_EMAIL} Почта: {change_request.user.email}\n"
                f"{EMOJI_FIELD} Поле: {change_request.field_name_ru}\n"
                f"{EMOJI_CURRENT} Текущее: {change_request.current_value or '-'}\n"
                f"{EMOJI_ARROW} Новое: {change_request.requested_value}\n"
                f"{EMOJI_COMMENT} Причина: {change_request.reason or 'Не указана'}\n"
                f"{EMOJI_CALENDAR} Создан: {change_request.created_at.strftime('%d.%m.%Y %H:%M')}\n"
                f"{EMOJI_ID} Статус: {status_map.get(change_request.status, change_request.status)}",
                parse_mode='HTML'
            )
        
        # ============================================
        # ПОДТВЕРДИТЬ ЗАНЯТИЕ (confirm_)
        # ============================================
        elif data.startswith('confirm_'):
            lesson_id = int(data.split('_')[1])
            from app.models import Lesson
            lesson = Lesson.query.get(lesson_id)
            if lesson:
                await query.edit_message_text(
                    f"{EMOJI_CHECK} Занятие подтверждено!\n\n"
                    f"Предмет: {lesson.student_subject.subject.full_name}\n"
                    f"Репетитор: {lesson.tutor.full_name}\n"
                    f"Дата: {lesson.scheduled_at.strftime('%d.%m.%Y %H:%M')}",
                    parse_mode='HTML'
                )
        
        # ============================================
        # СЧЕТА (view_invoice_)
        # ============================================
        elif data.startswith('view_invoice_'):
            invoice_id = int(data.split('_')[2])
            from app.models import Invoice
            invoice = Invoice.query.get(invoice_id)
            if invoice:
                await query.edit_message_text(
                    f"{EMOJI_MONEY} Счет #{invoice.id}\n\n"
                    f"Ученик: {invoice.student.full_name}\n"
                    f"Сумма: {invoice.total_amount} ₽\n"
                    f"Статус: {invoice.status}\n"
                    f"Создан: {invoice.created_at.strftime('%d.%m.%Y %H:%M')}",
                    parse_mode='HTML'
                )
        
        # ============================================
        # ЗАДАЧИ (view_task_)
        # ============================================
        elif data.startswith('view_task_'):
            task_id = int(data.split('_')[2])
            from app.models import Task
            task = Task.query.get(task_id)
            if task:
                await query.edit_message_text(
                    f"{EMOJI_WAVE} Задача #{task.id}\n\n"
                    f"Название: {task.title}\n"
                    f"От: {task.from_user.full_name}\n"
                    f"Кому: {task.to_user.full_name}\n"
                    f"Статус: {task.status}\n"
                    f"Создана: {task.created_at.strftime('%d.%m.%Y %H:%M')}",
                    parse_mode='HTML'
                )
        
        # ============================================
        # НЕИЗВЕСТНЫЙ CALLBACK
        # ============================================
        else:
            logger.warning(f"Unknown callback: {data}")
            await query.edit_message_text(f"Неизвестная команда: {data}")