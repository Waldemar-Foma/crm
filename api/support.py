from flask import Blueprint, request, jsonify, url_for
from flask_login import login_required, current_user
from app import db
from app.models import User, Task, SupportTicket, Notification, Student
from app.models.enums import TaskStatus, Role
from app.api.decorators import api_protected, api_csrf_required
from app.services.notification_service import NotificationService
from datetime import datetime, timedelta


support_api_bp = Blueprint('support_api', __name__)


# ============================================================
# ХЕЛПЕРЫ (только здесь!)
# ============================================================

def _normalize_phone(phone):
    """+7 900 123-45-67 → 79001234567"""
    if not phone:
        return ''
    digits = ''.join(c for c in str(phone) if c.isdigit())
    if len(digits) == 11 and digits[0] == '8':
        digits = '7' + digits[1:]
    return digits


def _normalize_telegram(tg):
    """@username → username (lowercase)"""
    if not tg:
        return ''
    return str(tg).strip().lstrip('@').lower()


def _find_student_by_contact(student_name, contact):
    contact_str = (contact or '').strip()
    name_str = (student_name or '').strip()

    phone_norm = _normalize_phone(contact_str)
    tg_norm = _normalize_telegram(contact_str) if contact_str.startswith('@') else ''
    email_like = contact_str if '@' in contact_str and not contact_str.startswith('@') else ''

    if name_str:
        candidates = Student.query.filter(
            Student.full_name.ilike(f'%{name_str}%')
        ).limit(20).all()

        for st in candidates:
            if phone_norm and _normalize_phone(st.phone) == phone_norm:
                return st, 'name+student_phone'
            if phone_norm and _normalize_phone(st.parent_phone) == phone_norm:
                return st, 'name+parent_phone'
            if tg_norm and st.messenger_id and tg_norm in st.messenger_id.lower():
                return st, 'name+messenger'
            if email_like and st.email and st.email.lower() == email_like.lower():
                return st, 'name+email'

    if phone_norm:
        st = Student.query.filter(
            db.or_(
                Student.phone.like(f'%{phone_norm[-10:]}%'),
                Student.parent_phone.like(f'%{phone_norm[-10:]}%'),
            )
        ).first()
        if st:
            return st, 'phone'

    if tg_norm:
        st = Student.query.filter(
            Student.messenger_id.ilike(f'%{tg_norm}%')
        ).first()
        if st:
            return st, 'telegram'

    if email_like:
        st = Student.query.filter(
            Student.email.ilike(email_like)
        ).first()
        if st:
            return st, 'email'

    return None, None


def _find_user_by_contact(student_name, contact):
    contact_str = (contact or '').strip()
    name_str = (student_name or '').strip()

    phone_norm = _normalize_phone(contact_str)
    tg_norm = _normalize_telegram(contact_str) if contact_str.startswith('@') else ''
    email_like = contact_str if '@' in contact_str and not contact_str.startswith('@') else ''

    query = User.query.filter(
        User.role.in_([Role.STUDENT.value, Role.PARENT.value]),
        User.is_active == True,
    )

    if name_str:
        query = query.filter(User.full_name.ilike(f'%{name_str}%'))

    users = query.limit(20).all()

    for u in users:
        if phone_norm and _normalize_phone(u.phone) == phone_norm:
            return u, 'user_phone'
        if tg_norm and u.telegram and tg_norm in u.telegram.lower():
            return u, 'user_telegram'
        if email_like and u.email and u.email.lower() == email_like.lower():
            return u, 'user_email'

    return None, None


def _resolve_manager(student_name, contact):
    manager = None
    matched_student = None
    matched_user = None
    matched_by = None

    student, by = _find_student_by_contact(student_name, contact)
    if student:
        matched_student = student
        matched_by = f'student:{by}'
        if student.manager_id:
            manager = User.query.get(student.manager_id)

    if not manager:
        user, by = _find_user_by_contact(student_name, contact)
        if user:
            matched_user = user
            matched_by = f'user:{by}'
            if user.student_id:
                st = Student.query.get(user.student_id)
                if st and st.manager_id:
                    matched_student = st
                    manager = User.query.get(st.manager_id)
            elif user.manager_id:
                manager = User.query.get(user.manager_id)

    if not manager:
        manager = User.query.filter(
            User.role.in_([Role.MANAGER.value, Role.DIRECTOR.value]),
            User.is_active == True,
        ).order_by(User.id).first()
        matched_by = matched_by or 'fallback:first_active_manager'

    return manager, matched_student, matched_user, matched_by


# ============================================================
# ПРИВАТНОЕ ОБРАЩЕНИЕ (требует авторизации)
# ============================================================
@support_api_bp.route('/submit', methods=['POST'])
@api_protected
def submit_ticket():
    data = request.get_json() or {}
    category = data.get('category')
    email_or_id = data.get('email_or_id')
    description = data.get('description')

    if not category:
        return jsonify({'error': 'Выберите категорию'}), 400

    manager = None
    if current_user.manager_id:
        manager = User.query.get(current_user.manager_id)

    ticket = SupportTicket(
        user_id=current_user.id,
        manager_id=manager.id if manager else None,
        category=category,
        email_or_id=email_or_id,
        description=description,
        status='new'
    )
    db.session.add(ticket)
    db.session.flush()

    category_names = {
        'password': 'Сброс пароля',
        'access': 'Проблемы с доступом',
        'faq': 'Вопрос из FAQ',
        'other': 'Другая проблема'
    }
    title = f"Обращение в поддержку: {category_names.get(category, category)}"
    desc = f"От: {current_user.full_name} ({current_user.display_id})\n"
    if email_or_id:
        desc += f"ID/Email: {email_or_id}\n"
    if description:
        desc += f"Описание: {description}\n"
    desc += f"Категория: {category_names.get(category, category)}"

    if manager:
        task = Task(
            from_user_id=current_user.id,
            to_user_id=manager.id,
            title=title,
            description=desc,
            status=TaskStatus.ISSUED.value,
            due_date=None
        )
        db.session.add(task)
        db.session.flush()

        NotificationService.send(
            user_id=manager.id,
            title=f"📩 Новое обращение от {current_user.full_name}",
            message=desc[:200] + ('...' if len(desc) > 200 else ''),
            type='warning',
            is_sticky=True,
            link=url_for('tasks.view_task', task_id=task.id, _external=True)
        )

    db.session.commit()

    return jsonify({
        'success': True,
        'message': 'Обращение отправлено. Менеджер получит уведомление.',
        'ticket_id': ticket.id
    })


# ============================================================
# ПУБЛИЧНОЕ ОБРАЩЕНИЕ (БЕЗ АВТОРИЗАЦИИ)
# ============================================================
@support_api_bp.route('/public', methods=['POST'])
@api_csrf_required
def submit_public_ticket():
    if request.is_json:
        data = request.get_json() or {}
    else:
        data = request.form.to_dict()

    student_name = (data.get('student_name') or '').strip()
    contact = (data.get('contact') or '').strip()
    description = (data.get('description') or '').strip()

    if not student_name or not contact:
        return jsonify({'error': 'Укажите ФИО и контакт'}), 400

    ip = request.remote_addr or '0.0.0.0'
    one_hour_ago = datetime.utcnow() - timedelta(hours=1)

    recent_count = SupportTicket.query.filter(
        SupportTicket.created_at >= one_hour_ago,
        SupportTicket.email_or_id.like(f'ip:{ip}%')
    ).count()

    if recent_count >= 3:
        return jsonify({
            'error': 'Слишком много обращений с вашего адреса. Попробуйте через час.'
        }), 429

    manager, matched_student, matched_user, matched_by = _resolve_manager(
        student_name, contact
    )

    is_known_user = matched_student is not None or matched_user is not None

    ticket = SupportTicket(
        user_id=matched_user.id if matched_user else None,
        manager_id=manager.id if manager else None,
        category='password_reset',
        title=f'Запрос на сброс пароля: {student_name}',
        email_or_id=f'ip:{ip} | {contact}',
        description=(
            f'Контакт: {contact}\n'
            f'Совпадение: {matched_by or "не найден"}\n'
            f'Найден в системе: {"да" if is_known_user else "нет"}\n\n'
            f'{description}'
        ),
        status='new',
    )
    db.session.add(ticket)
    db.session.flush()

    if manager:
        lines = [
            f'👤 ФИО: {student_name}',
            f'📞 Контакт: {contact}',
        ]
        if matched_student:
            lines.append(f'🆔 Ученик #{matched_student.id}: {matched_student.full_name}')
            if matched_student.status:
                lines.append(f'📊 Статус: {matched_student.status}')
        if matched_user:
            lines.append(f'👔 Аккаунт: {matched_user.display_id} ({matched_user.role})')
        if not is_known_user:
            lines.append('⚠️ Пользователь НЕ найден в системе')
        if description:
            lines.append(f'💬 Описание: {description}')
        lines.append(f'🌐 IP: {ip}')
        lines.append(f'🎫 Тикет #{ticket.id}')

        NotificationService.send(
            user_id=manager.id,
            title=f'🔑 Запрос на сброс пароля: {student_name}',
            message='\n'.join(lines),
            type='warning',
            is_sticky=True,
            link=url_for('profile.manager_requests', _external=True),
        )

    db.session.commit()

    return jsonify({
        'success': True,
        'message': (
            'Обращение отправлено. Менеджер свяжется с вами.'
            if manager else
            'Обращение зарегистрировано. Мы свяжемся с вами.'
        ),
        'ticket_id': ticket.id,
        'found_in_system': is_known_user,
    }), 201