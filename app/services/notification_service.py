import logging
from datetime import datetime, timedelta
from flask import url_for
from app import db
from app.models import Notification, Task, User
from app.services.telegram_service import send_telegram_message_sync
from app.services.max_service import send_max_message_sync

logger = logging.getLogger(__name__)


class NotificationService:
    
    @staticmethod
    def _send_external_notifications(user_id: int, title: str, message: str, link: str = None):
        """Отправка системного уведомления во все подключенные мессенджеры (Telegram / MAX)"""
        user = User.query.get(user_id)
        if not user:
            return

        text = f"🔔 *{title}*\n\n{message}"
        if link:
            text += f"\n\n🔗 Ссылка: {link}"

        # 1. Отправка в MAX
        max_id = getattr(user, 'max_user_id', None)
        max_enabled = getattr(user, 'max_notifications', True)
        if max_id and max_enabled:
            try:
                send_max_message_sync(max_id, text)
            except Exception as e:
                logger.error(f"Ошибка отправки внешней нотификации в MAX (user_id={user_id}): {e}")

        # 2. Отправка в Telegram
        tg_id = getattr(user, 'telegram_id', None)
        tg_enabled = getattr(user, 'telegram_notifications', True)
        if tg_id and tg_enabled:
            try:
                send_telegram_message_sync(tg_id, text)
            except Exception as e:
                logger.error(f"Ошибка отправки внешней нотификации в Telegram (user_id={user_id}): {e}")

        try:
            from app.services.push_service import PushService
            PushService.send(user_id, title, message, link)
        except Exception as e:
            logger.error(f"Ошибка Web Push (user_id={user_id}): {e}")

    @staticmethod
    def send(user_id, title, message, type='info', is_sticky=False, link=None):
        """Отправить уведомление пользователю (в БД и мессенджеры)"""
        notification = Notification(
            user_id=user_id,
            title=title,
            message=message,
            type=type,
            is_sticky=is_sticky,
            link=link
        )
        db.session.add(notification)
        db.session.commit()
        
        # Дублируем уведомление во внешние каналы
        NotificationService._send_external_notifications(user_id, title, message, link)
        
        return notification
    
    @staticmethod
    def send_task_notification(task_id):
        """Создать липкое уведомление о новой задаче"""
        task = Task.query.get(task_id)
        if not task:
            return None
        
        # Проверяем, не было ли уже уведомления для этой задачи
        if task.notification_id:
            notification = Notification.query.get(task.notification_id)
            if notification:
                notification.is_read = False
                notification.created_at = datetime.utcnow()
                db.session.commit()
                
                # Повторно уведомляем внешние каналы
                NotificationService._send_external_notifications(
                    task.to_user_id, 
                    notification.title, 
                    notification.message, 
                    notification.link
                )
                return notification
        
        # Создаём новое уведомление
        title = f"Новая задача: {task.title}"
        message = f"От: {task.from_user.full_name}\nСрок: {task.due_date.strftime('%d.%m.%Y') if task.due_date else 'Не указан'}"
        
        try:
            link = url_for('tasks.view_task', task_id=task.id, _external=True)
        except Exception:
            link = None
        
        notification = Notification(
            user_id=task.to_user_id,
            title=title,
            message=message,
            type='warning',
            is_sticky=True,
            link=link
        )
        db.session.add(notification)
        db.session.flush()
        
        # Связываем задачу с уведомлением
        task.notification_id = notification.id
        db.session.commit()
        
        # Уведомляем во внешние каналы
        NotificationService._send_external_notifications(task.to_user_id, title, message, link)
        
        return notification
    
    @staticmethod
    def get_unread(user_id):
        return Notification.query.filter_by(
            user_id=user_id,
            is_read=False
        ).order_by(Notification.created_at.desc()).all()
    
    @staticmethod
    def get_all(user_id, limit=50):
        return Notification.query.filter_by(
            user_id=user_id
        ).order_by(Notification.created_at.desc()).limit(limit).all()
    
    @staticmethod
    def mark_as_read(notification_id, user_id):
        notification = Notification.query.filter_by(
            id=notification_id,
            user_id=user_id
        ).first_or_404()
        notification.is_read = True
        notification.read_at = datetime.utcnow()
        db.session.commit()
        return notification
    
    @staticmethod
    def mark_all_as_read(user_id):
        Notification.query.filter_by(
            user_id=user_id,
            is_read=False
        ).update({'is_read': True, 'read_at': datetime.utcnow()})
        db.session.commit()
    
    @staticmethod
    def cleanup_old_notifications(days=7):
        cutoff = datetime.utcnow() - timedelta(days=days)
        result = Notification.query.filter(
            Notification.created_at < cutoff
        ).delete()
        db.session.commit()
        return result
    
    @staticmethod
    def get_unread_count(user_id):
        return Notification.query.filter_by(
            user_id=user_id,
            is_read=False
        ).count()