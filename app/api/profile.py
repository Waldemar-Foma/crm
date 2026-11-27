from flask import Blueprint, request, jsonify, url_for
from flask_login import login_required, current_user
from app import db
from app.models import User, ChangeRequest, Student
from app.services.notification_service import NotificationService
from app.api.decorators import api_protected
from datetime import datetime

# Безопасный импорт Telegram-функций:
# если что-то из них ещё не реализовано — используем заглушки.
try:
    from app.services.telegram_service import (
        send_change_request_notification,
        send_request_approved_notification,
        send_request_rejected_notification,
    )
except ImportError:
    def send_change_request_notification(*args, **kwargs):
        pass

    def send_request_approved_notification(*args, **kwargs):
        pass

    def send_request_rejected_notification(*args, **kwargs):
        pass

profile_api_bp = Blueprint('profile_api', __name__)

AVATAR_MIN = 1
AVATAR_MAX = 6  # ← синхронизировано с фронтендом (AVATAR_COUNT = 6)


def get_field_name_ru(field_name):
    names = {
        'full_name': 'ФИО',
        'phone': 'Телефон',
        'telegram': 'Telegram',
        'timezone': 'Часовой пояс',
        'grade': 'Класс',
        'email': 'Email',
        'parent_name': 'Имя родителя',
        'parent_phone': 'Телефон родителя',
        'parent_messenger': 'Messenger родителя'
    }
    return names.get(field_name, field_name)


def get_role_name_ru(role):
    roles = {
        'DIRECTOR': 'Руководитель',
        'MANAGER': 'Менеджер',
        'TUTOR': 'Репетитор',
        'STUDENT': 'Ученик'
    }
    return roles.get(role, role)


# ============================================
# ПОЛУЧЕНИЕ ПРОФИЛЯ
# ============================================

@profile_api_bp.route('/', methods=['GET'])
@login_required
def get_profile():
    """Получить данные профиля"""
    user = User.query.get(current_user.id)

    student = Student.query.filter_by(email=user.email).first()

    # Единый ID аватара: и avatar, и avatar_id всегда одинаковые
    avatar_id = user.avatar if user.avatar else 1
    if avatar_id < AVATAR_MIN or avatar_id > AVATAR_MAX:
        avatar_id = 1

    return jsonify({
        'id': user.id,
        'full_name': user.full_name,
        'email': user.email,
        'display_id': user.display_id,
        'role': user.role,
        'role_name_ru': get_role_name_ru(user.role),
        'phone': user.phone,
        'telegram': user.telegram,
        'timezone': user.timezone or 'Europe/Moscow',
        'grade': student.grade if student else None,
        'parent_name': student.parent_name if student else None,
        'parent_phone': student.parent_phone if student else None,
        'parent_messenger': student.parent_messenger if student else None,
        'avatar': avatar_id,
        'avatar_id': avatar_id,  # ← дублируем для шаблотов, которые ждут avatar_id
        'isOnboarded': bool((user.notification_settings or {}).get('onboarded')),
    })


@profile_api_bp.route('/onboarding', methods=['POST'])
@api_protected
def complete_onboarding():
    from sqlalchemy.orm.attributes import flag_modified
    user = User.query.get(current_user.id)
    raw = dict(user.notification_settings or {})
    raw['onboarded'] = True
    user.notification_settings = raw
    flag_modified(user, 'notification_settings')
    db.session.commit()
    return jsonify({'success': True, 'isOnboarded': True})


# ============================================
# ИЗМЕНЕНИЕ НАСТРОЕК (БЕЗ ЗАПРОСА)
# ============================================

@profile_api_bp.route('/settings', methods=['PUT'])
@api_protected
def update_settings():
    """Обновление настроек (telegram, timezone, telegram_notifications)"""
    data = request.get_json(silent=True) or {}
    user = User.query.get(current_user.id)

    allowed_fields = ['telegram', 'timezone', 'telegram_notifications', 'max_notifications']
    updated = []

    if 'full_name' in data:
        name = (data.get('full_name') or '').strip()
        if len(name) < 2 or len(name) > 100:
            return jsonify({'error': 'Укажите имя от 2 до 100 символов'}), 400
        user.full_name = name
        updated.append('full_name')

    if 'phone' in data:
        phone = (data.get('phone') or '').strip()
        if phone and (len(phone) < 6 or len(phone) > 20):
            return jsonify({'error': 'Укажите телефон'}), 400
        user.phone = phone or None
        updated.append('phone')

    if 'email' in data:
        email = (data.get('email') or '').strip().lower()
        if '@' not in email or '.' not in email.split('@')[-1] or len(email) > 100:
            return jsonify({'error': 'Укажите email'}), 400
        taken = User.query.filter(User.email == email, User.id != user.id).first()
        if taken:
            return jsonify({'error': 'Этот email уже занят'}), 400
        user.email = email
        updated.append('email')

    for field in allowed_fields:
        if field in data and data[field] is not None:
            if field == 'telegram_notifications':
                setattr(user, field, bool(data[field]))
            elif field == 'telegram':
                value = data[field].strip().lstrip('@') if data[field] else ''
                setattr(user, field, value)
            else:
                setattr(user, field, data[field].strip() if isinstance(data[field], str) else data[field])
            updated.append(field)

    db.session.commit()

    return jsonify({
        'success': True,
        'message': 'Данные сохранены' if updated else 'Ничего не изменено',
        'updated': updated
    })


# ============================================
# ИЗМЕНЕНИЕ АВАТАРА
# ============================================

@profile_api_bp.route('/avatar', methods=['POST'])
@api_protected
def update_avatar():
    """Обновление аватара"""
    data = request.get_json() or {}
    avatar_id = data.get('avatar_id')

    # Приводим к int (на случай, если пришло строкой)
    try:
        avatar_id = int(avatar_id)
    except (TypeError, ValueError):
        return jsonify({'error': 'avatar_id должен быть числом'}), 400

    if avatar_id < AVATAR_MIN or avatar_id > AVATAR_MAX:
        return jsonify({
            'error': f'Неверный ID аватара (доступны {AVATAR_MIN}-{AVATAR_MAX})'
        }), 400

    user = User.query.get(current_user.id)
    user.avatar = avatar_id
    db.session.commit()

    return jsonify({
        'success': True,
        'message': 'Аватар обновлен',
        'avatar_id': avatar_id,
        'avatar': avatar_id
    })


# ============================================
# ЗАПРОСЫ НА ИЗМЕНЕНИЕ (ДЛЯ УЧЕНИКОВ)
# ============================================

@profile_api_bp.route('/request-change', methods=['POST'])
@api_protected
def request_change():
    """Запрос на изменение данных (только для STUDENT)"""
    if current_user.role != 'STUDENT':
        return jsonify({'error': 'Только ученики могут отправлять запросы'}), 403

    data = request.get_json()
    field_name = data.get('field_name')
    requested_value = data.get('requested_value')
    reason = data.get('reason')

    allowed_fields = ['phone', 'grade', 'full_name', 'parent_name', 'parent_phone', 'parent_messenger']

    if not field_name:
        return jsonify({'error': 'Укажите поле'}), 400

    if field_name not in allowed_fields:
        return jsonify({'error': f'Поле "{field_name}" нельзя изменить по запросу'}), 400

    if not requested_value:
        return jsonify({'error': 'Укажите новое значение'}), 400

    if reason and len(reason) < 10:
        return jsonify({'error': 'Причина должна быть не менее 10 символов'}), 400

    student = None
    if getattr(current_user, 'student_id', None):
        student = Student.query.get(current_user.student_id)
    if student is None and current_user.email:
        student = Student.query.filter_by(email=current_user.email).first()

    manager_id = None
    if student and student.manager_id:
        manager_id = student.manager_id
    elif current_user.manager_id:
        manager_id = current_user.manager_id
    else:
        manager = User.query.filter_by(role='MANAGER', is_active=True).order_by(User.id.asc()).first()
        if manager is None:
            manager = User.query.filter_by(role='DIRECTOR', is_active=True).order_by(User.id.asc()).first()
        manager_id = manager.id if manager else None

    current_value = None
    if hasattr(current_user, field_name):
        current_value = getattr(current_user, field_name)
    elif student and hasattr(student, field_name):
        current_value = getattr(student, field_name)

    change_request = ChangeRequest(
        user_id=current_user.id,
        manager_id=manager_id,
        field_name=field_name,
        field_name_ru=get_field_name_ru(field_name),
        current_value=str(current_value) if current_value else None,
        requested_value=str(requested_value),
        reason=reason or '',
        status='pending'
    )

    db.session.add(change_request)
    db.session.commit()

    if manager_id:
        NotificationService.send(
            user_id=manager_id,
            title=f"📝 Запрос на изменение от {current_user.full_name}",
            message=f"Поле: {get_field_name_ru(field_name)}\nНовое значение: {requested_value}\nПричина: {reason or 'Не указана'}",
            type='warning',
            is_sticky=True,
            link=url_for('profile.manager_requests', _external=True)
        )

        manager = User.query.get(manager_id)
        if manager and manager.telegram_id and manager.telegram_notifications:
            try:
                from app.services.telegram_service import send_telegram_notification
                message = (
                    f"📝 **Новый запрос на изменение данных**\n\n"
                    f"👤 Ученик: {current_user.full_name}\n"
                    f"📧 Email: {current_user.email}\n"
                    f"📌 Поле: {get_field_name_ru(field_name)}\n"
                    f"🔄 Текущее: {current_value or '—'}\n"
                    f"➡️ Новое: {requested_value}\n"
                    f"💬 Причина: {reason or 'Не указана'}\n\n"
                    f"🆔 Запрос #{change_request.id}\n"
                    f"📅 Создан: {change_request.created_at.strftime('%d.%m.%Y %H:%M')}"
                )
                buttons = [
                    {'text': '✅ Одобрить', 'callback': f'approve_request_{change_request.id}'},
                    {'text': '❌ Отклонить', 'callback': f'reject_request_{change_request.id}'},
                    {'text': '📋 Посмотреть', 'callback': f'view_request_{change_request.id}'}
                ]
                send_telegram_notification(manager.telegram_id, message, buttons)
            except Exception as e:
                print(f"[telegram] Ошибка отправки менеджеру: {e}")

    return jsonify({
        'success': True,
        'message': 'Запрос отправлен менеджеру на рассмотрение',
        'request_id': change_request.id
    })


@profile_api_bp.route('/change-requests', methods=['GET'])
@login_required
def get_change_requests():
    """Получить запросы пользователя"""
    if current_user.role != 'STUDENT':
        return jsonify({'error': 'Доступ запрещён'}), 403

    requests = ChangeRequest.query.filter_by(
        user_id=current_user.id
    ).order_by(ChangeRequest.created_at.desc()).all()

    return jsonify({
        'requests': [{
            'id': r.id,
            'field_name': r.field_name,
            'field_name_ru': r.field_name_ru or get_field_name_ru(r.field_name),
            'current_value': r.current_value,
            'requested_value': r.requested_value,
            'status': r.status,
            'reason': r.reason,
            'review_comment': r.review_comment,
            'created_at': r.created_at.isoformat() if r.created_at else None,
            'reviewed_at': r.reviewed_at.isoformat() if r.reviewed_at else None
        } for r in requests]
    })


# ============================================
# УПРАВЛЕНИЕ ЗАПРОСАМИ (ДЛЯ МЕНЕДЖЕРА)
# ============================================

@profile_api_bp.route('/manager/requests', methods=['GET'])
@login_required
def get_manager_requests():
    """Получить запросы для менеджера"""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        return jsonify({'error': 'Доступ запрещён'}), 403

    query = ChangeRequest.query.filter_by(manager_id=current_user.id)

    status = request.args.get('status', 'pending')
    if status != 'all':
        query = query.filter_by(status=status)

    requests = query.order_by(
        ChangeRequest.status == 'pending',
        ChangeRequest.created_at.desc()
    ).all()

    return jsonify({
        'requests': [{
            'id': r.id,
            'user_id': r.user_id,
            'user_name': r.user.full_name,
            'user_email': r.user.email,
            'field_name': r.field_name,
            'field_name_ru': r.field_name_ru or get_field_name_ru(r.field_name),
            'current_value': r.current_value,
            'requested_value': r.requested_value,
            'reason': r.reason,
            'status': r.status,
            'review_comment': r.review_comment,
            'created_at': r.created_at.isoformat() if r.created_at else None,
            'reviewed_at': r.reviewed_at.isoformat() if r.reviewed_at else None
        } for r in requests]
    })


@profile_api_bp.route('/manager/requests/count', methods=['GET'])
@login_required
def get_pending_count():
    """Получить количество ожидающих запросов для менеджера"""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        return jsonify({'count': 0})

    count = ChangeRequest.query.filter_by(
        manager_id=current_user.id,
        status='pending'
    ).count()

    return jsonify({'count': count})


@profile_api_bp.route('/manager/requests/<int:request_id>/approve', methods=['POST'])
@api_protected
def approve_request(request_id):
    """Одобрить запрос и применить изменения"""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        return jsonify({'error': 'Доступ запрещён'}), 403

    change_request = ChangeRequest.query.get_or_404(request_id)

    if change_request.manager_id != current_user.id and current_user.role != 'DIRECTOR':
        return jsonify({'error': 'Запрос не принадлежит этому менеджеру'}), 403

    if change_request.status != 'pending':
        return jsonify({'error': f'Запрос уже {change_request.status}'}), 400

    data = request.get_json() or {}
    comment = data.get('comment', '')

    user = User.query.get(change_request.user_id)
    if not user:
        return jsonify({'error': 'Пользователь не найден'}), 404

    field_name = change_request.field_name
    requested_value = change_request.requested_value

    updated = False

    if hasattr(user, field_name):
        if field_name in ['grade']:
            setattr(user, field_name, int(requested_value) if requested_value else None)
        else:
            setattr(user, field_name, requested_value)
        updated = True

    student = Student.query.filter_by(email=user.email).first()
    if student and hasattr(student, field_name):
        if field_name in ['grade']:
            setattr(student, field_name, int(requested_value) if requested_value else None)
        else:
            setattr(student, field_name, requested_value)
        updated = True

    if not updated:
        return jsonify({'error': f'Поле {field_name} не найдено'}), 400

    change_request.status = 'approved'
    change_request.review_comment = comment
    change_request.reviewed_at = datetime.utcnow()

    db.session.commit()

    NotificationService.send(
        user_id=user.id,
        title="✅ Ваш запрос одобрен",
        message=f"Запрос на изменение поля '{change_request.field_name_ru or get_field_name_ru(field_name)}' одобрен. Новое значение: {requested_value}",
        type='success',
        is_sticky=False,
        link=url_for('profile.index', _external=True)
    )

    if user and user.telegram_id and user.telegram_notifications:
        try:
            from app.services.telegram_service import send_telegram_notification
            message = (
                f"✅ **Ваш запрос одобрен!**\n\n"
                f"📌 Поле: {change_request.field_name_ru or get_field_name_ru(field_name)}\n"
                f"🔄 Новое значение: {requested_value}\n"
                f"👤 Менеджер: {current_user.full_name}\n"
                f"💬 Комментарий: {comment or 'Без комментария'}\n\n"
                f"🆔 Запрос #{change_request.id}"
            )
            send_telegram_notification(
                user.telegram_id,
                message,
                [{'text': '✅ Ознакомлен', 'callback': f'ack_request_{change_request.id}'}]
            )
        except Exception as e:
            print(f"[telegram] Ошибка отправки ученику: {e}")

    return jsonify({'success': True, 'message': 'Запрос одобрен и изменения применены'})


@profile_api_bp.route('/manager/requests/<int:request_id>/reject', methods=['POST'])
@api_protected
def reject_request(request_id):
    """Отклонить запрос"""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        return jsonify({'error': 'Доступ запрещён'}), 403

    change_request = ChangeRequest.query.get_or_404(request_id)

    if change_request.manager_id != current_user.id and current_user.role != 'DIRECTOR':
        return jsonify({'error': 'Запрос не принадлежит этому менеджеру'}), 403

    if change_request.status != 'pending':
        return jsonify({'error': f'Запрос уже {change_request.status}'}), 400

    data = request.get_json() or {}
    comment = data.get('comment')

    if not comment or len(comment) < 10:
        return jsonify({'error': 'Укажите причину отклонения (минимум 10 символов)'}), 400

    change_request.status = 'rejected'
    change_request.review_comment = comment
    change_request.reviewed_at = datetime.utcnow()

    db.session.commit()

    user = User.query.get(change_request.user_id)
    if user:
        NotificationService.send(
            user_id=user.id,
            title="❌ Ваш запрос отклонён",
            message=f"Запрос на изменение поля '{change_request.field_name_ru or get_field_name_ru(change_request.field_name)}' отклонён. Причина: {comment}",
            type='danger',
            is_sticky=False,
            link=url_for('profile.index', _external=True)
        )

    if user and user.telegram_id and user.telegram_notifications:
        try:
            from app.services.telegram_service import send_telegram_notification
            message = (
                f"❌ **Ваш запрос отклонён**\n\n"
                f"📌 Поле: {change_request.field_name_ru or get_field_name_ru(change_request.field_name)}\n"
                f"👤 Менеджер: {current_user.full_name}\n"
                f"💬 Причина: {comment}\n\n"
                f"🆔 Запрос #{change_request.id}"
            )
            send_telegram_notification(
                user.telegram_id,
                message,
                [{'text': '✅ Ознакомлен', 'callback': f'ack_request_{change_request.id}'}]
            )
        except Exception as e:
            print(f"[telegram] Ошибка отправки ученику: {e}")

    return jsonify({'success': True, 'message': 'Запрос отклонён'})


@profile_api_bp.route('/manager/requests/<int:request_id>/sticky', methods=['POST'])
@api_protected
def send_sticky_notification(request_id):
    """Отправить липкое уведомление ученику"""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        return jsonify({'error': 'Доступ запрещён'}), 403

    change_request = ChangeRequest.query.get_or_404(request_id)

    if change_request.manager_id != current_user.id and current_user.role != 'DIRECTOR':
        return jsonify({'error': 'Запрос не принадлежит этому менеджеру'}), 403

    data = request.get_json() or {}
    message = data.get('message')

    if not message or len(message) < 10:
        return jsonify({'error': 'Сообщение должно быть не менее 10 символов'}), 400

    user = User.query.get(change_request.user_id)
    if user:
        NotificationService.send(
            user_id=user.id,
            title=f"📌 Уточнение по запросу от {current_user.full_name}",
            message=message,
            type='warning',
            is_sticky=True,
            link=url_for('profile.index', _external=True)
        )

    return jsonify({'success': True, 'message': 'Уведомление отправлено'})