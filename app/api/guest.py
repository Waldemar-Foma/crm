from flask import Blueprint, request, jsonify, session as flask_session, url_for
from flask_login import login_user, logout_user, current_user
from app import db
from app.models import GuestSession, User, Lesson, Lead
from app.services.guest_service import GuestService
from app.api.decorators import api_protected
from app.models.enums import Role
from datetime import datetime
import secrets
import string

guest_api_bp = Blueprint('guest_api', __name__)


# ============================================================
# АВТОРИЗАЦИЯ ПО КОДУ
# ============================================================
@guest_api_bp.route('/auth', methods=['POST'])
def guest_auth():
    """Авторизация гостя по 6-символьному коду из Lesson.guest_code."""
    data = request.get_json(silent=True) or {}
    code = (data.get('code') or '').strip().upper()

    if not code:
        return jsonify({'error': 'Введите код приглашения'}), 400

    if len(code) != 6:
        return jsonify({
            'error': f'Код должен содержать 6 символов. Введено: {len(code)}'
        }), 400

    session, error = GuestService.authenticate_guest(code)

    if error:
        status = 404 if 'не найден' in error else 401
        return jsonify({'error': error}), status

    lesson = session.lesson
    if not lesson:
        return jsonify({'error': 'Урок не найден'}), 404

    user = None
    if session.user_id:
        user = User.query.get(session.user_id)

    guest_email = f'guest_{lesson.guest_code}@crm.local'

    if not user:
        user = User.query.filter_by(email=guest_email).first()

    if not user:
        user = User(
            email=guest_email,
            password_hash='guest_password',
            full_name=f'Гость {lesson.guest_code}',
            role=Role.GUEST.value,
            is_active=True,
            display_name='Гость',
        )
        db.session.add(user)
        db.session.flush()

    session.user_id = user.id

    flask_session['guest_code'] = lesson.guest_code
    flask_session['guest_session_id'] = session.id

    login_user(user)
    db.session.commit()

    return jsonify({
        'success': True,
        'message': 'Добро пожаловать!',
        'redirect': '/guest/dashboard',
        'guest_code': lesson.guest_code,
    })


# ============================================================
# ГЕНЕРАЦИЯ ССЫЛКИ ДЛЯ ГОСТЯ (по заявке)
# ============================================================
@guest_api_bp.route('/leads/<int:lead_id>/guest-link', methods=['GET'])
@api_protected
def get_guest_link(lead_id):
    """Генерирует (или возвращает существующий) код и ссылку для гостя по заявке."""
    lead = Lead.query.get_or_404(lead_id)

    # ✅ ДОБАВЛЕН DIRECTOR
    if current_user.role not in (Role.MANAGER.value, Role.DIRECTOR.value):
        return jsonify({'error': 'Доступ запрещён'}), 403

    # Ищем пробный урок по этому лиду
    lesson = Lesson.query.filter_by(lead_id=lead.id, is_trial=True).first()

    # ⚠️ Если урока нет — создаём (раньше возвращали 404)
    if not lesson:
        from datetime import timedelta

        scheduled_at = lead.trial_date
        if not scheduled_at:
            tomorrow = datetime.utcnow() + timedelta(days=1)
            scheduled_at = tomorrow.replace(hour=10, minute=0, second=0, microsecond=0)

        lesson = Lesson(
            student_id=None,
            student_subject_id=None,
            tutor_id=lead.tutor_id,
            lead_id=lead.id,
            scheduled_at=scheduled_at,
            duration_hours=1,
            is_trial=True,
            guest_code=Lesson.generate_guest_code(),
            is_offer_signed=False,
        )
        db.session.add(lesson)
        db.session.flush()

    # Если кода нет — генерируем
    if not lesson.guest_code:
        lesson.guest_code = Lesson.generate_guest_code()
        db.session.flush()

    # ✅ Гарантируем наличие GuestSession
    gs = GuestSession.query.filter_by(lesson_id=lesson.id).first()
    if not gs:
        GuestSession.create(lesson_id=lesson.id, ttl_days=7)

    db.session.commit()

    # ✅ Унифицированный URL — совпадает с роутом /guest/login
    # Используем относительный путь, чтобы работало и за прокси
    guest_link = url_for('guest.login', code=lesson.guest_code, _external=True)

    return jsonify({
        'success': True,
        'guest_code': lesson.guest_code,
        'guest_link': guest_link,
    })


# ============================================================
# ВЫХОД
# ============================================================
@guest_api_bp.route('/logout', methods=['POST'])
def guest_logout():
    """Выход гостя."""
    if current_user.is_authenticated:
        logout_user()

    flask_session.pop('guest_code', None)
    flask_session.pop('guest_session_id', None)

    return jsonify({'success': True, 'message': 'Вы вышли из системы'})


# ============================================================
# АКЦЕПТ ОФЕРТЫ
# ============================================================
@guest_api_bp.route('/offer/accept', methods=['POST'])
@api_protected
def accept_offer():
    """Гость подтверждает оферту перед вводным уроком."""
    if current_user.role not in (Role.GUEST.value, Role.STUDENT.value):
        return jsonify({'error': 'Доступ запрещён'}), 403

    data = request.get_json() or {}
    accept_offer_flag = data.get('accept_offer', False)
    accept_ip_rules = data.get('accept_ip_rules', False)

    if not (accept_offer_flag and accept_ip_rules):
        return jsonify({'error': 'Необходимо принять оба документа'}), 400

    session_id = flask_session.get('guest_session_id')
    if not session_id:
        return jsonify({'error': 'Сессия не найдена'}), 400

    session = GuestSession.query.get(session_id)
    if not session:
        return jsonify({'error': 'Сессия не найдена'}), 400

    lesson = session.lesson
    if not lesson:
        return jsonify({'error': 'Урок не найден'}), 404

    if lesson.is_offer_signed:
        return jsonify({'success': True, 'message': 'Оферта уже принята'})

    from app.services.offer_service import OfferService
    OfferService.accept_offer_guest(
        lead_id=lesson.lead_id,
        client_name=lesson.lead.student_name if lesson.lead else 'Гость',
        guest_identifier=lesson.guest_code,
    )

    lesson.is_offer_signed = True
    db.session.commit()

    return jsonify({
        'success': True,
        'message': 'Оферта принята',
        'is_offer_signed': True,
    })


# ============================================================
# СТАТУС УРОКА
# ============================================================
@guest_api_bp.route('/lesson-status', methods=['GET'])
@api_protected
def lesson_status():
    """Статус урока и таймер до видеосвязи."""
    if current_user.role not in (Role.GUEST.value, Role.STUDENT.value):
        return jsonify({'error': 'Доступ запрещён'}), 403

    session_id = flask_session.get('guest_session_id')
    if not session_id:
        return jsonify({'error': 'Сессия не найдена'}), 400

    session = GuestSession.query.get(session_id)
    if not session or not session.lesson:
        return jsonify({'error': 'Урок не найден'}), 404

    lesson = session.lesson
    now = datetime.utcnow()

    can_join = (lesson.scheduled_at - now).total_seconds() <= 600

    return jsonify({
        'lesson_id': lesson.id,
        'scheduled_at': lesson.scheduled_at.isoformat(),
        'is_offer_signed': lesson.is_offer_signed,
        'can_join': can_join,
        'seconds_until_start': max(0, int((lesson.scheduled_at - now).total_seconds())),
        'meeting_link': lesson.meeting_link,
    })


# ============================================================
# ОБРАТНАЯ СВЯЗЬ
# ============================================================
@guest_api_bp.route('/feedback', methods=['POST'])
@api_protected
def submit_feedback():
    """Отправить отзыв о занятии."""
    if current_user.role not in (Role.GUEST.value, Role.STUDENT.value):
        return jsonify({'error': 'Доступ запрещён'}), 403

    data = request.get_json()
    feedback = (data.get('feedback') or '').strip()

    if len(feedback) < 10:
        return jsonify({'error': 'Отзыв должен содержать минимум 10 символов'}), 400

    return jsonify({'success': True, 'message': 'Спасибо за отзыв!'})