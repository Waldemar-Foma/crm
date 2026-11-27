from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app.models import Notification
from app.services.notification_service import NotificationService
from app.api.decorators import api_protected

notifications_api_bp = Blueprint('notifications_api', __name__)


def _ensure_notifications_table():
    from app import db
    Notification.__table__.create(db.engine, checkfirst=True)


@notifications_api_bp.route('/', methods=['GET'])
@login_required
def get_notifications():
    _ensure_notifications_table()
    """Получить уведомления (с фильтром)"""
    filter_type = request.args.get('filter', 'unread')  # unread, all, sticky
    
    if filter_type == 'unread':
        notifications = NotificationService.get_unread(current_user.id)
    elif filter_type == 'sticky':
        notifications = Notification.query.filter_by(
            user_id=current_user.id,
            is_sticky=True,
            is_read=False
        ).order_by(Notification.created_at.desc()).all()
    else:
        notifications = NotificationService.get_all(current_user.id)
    
    return jsonify({
        'notifications': [{
            'id': n.id,
            'title': n.title,
            'message': n.message,
            'type': n.type,
            'is_sticky': n.is_sticky,
            'is_read': n.is_read,
            'link': n.link,
            'created_at': n.created_at.isoformat() if n.created_at else None
        } for n in notifications]
    })

@notifications_api_bp.route('/<int:notification_id>/read', methods=['POST'])
@api_protected
def mark_as_read(notification_id):
    """Отметить как прочитанное"""
    notification = NotificationService.mark_as_read(notification_id, current_user.id)
    return jsonify({'success': True, 'message': 'Уведомление отмечено как прочитанное'})

@notifications_api_bp.route('/read-all', methods=['POST'])
@api_protected
def mark_all_as_read():
    """Отметить все как прочитанные"""
    NotificationService.mark_all_as_read(current_user.id)
    return jsonify({'success': True, 'message': 'Все уведомления отмечены как прочитанные'})

@notifications_api_bp.route('/count', methods=['GET'])
@login_required
def get_unread_count():
    """Получить количество непрочитанных"""
    _ensure_notifications_table()
    count = NotificationService.get_unread_count(current_user.id)
    return jsonify({'count': count})