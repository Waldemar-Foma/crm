from flask import Blueprint, render_template, request, redirect, url_for, flash, session as flask_session
from flask_login import login_required, current_user, login_user, logout_user
from app import db
from app.models import GuestSession, User, Lesson
from app.services.guest_service import GuestService
from app.models.enums import Role

guest_bp = Blueprint('guest', __name__)

@guest_bp.route('/login')
def login():
    """Страница входа для гостя — редиректим на общий /auth/login."""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard.index'))

    code = request.args.get('code')
    if code:
        return redirect(url_for('auth.login', code=code))

    return redirect(url_for('auth.login'))

@guest_bp.route('/dashboard')
@login_required
def dashboard():
    """Дашборд гостя."""
    if current_user.role not in ['GUEST', 'STUDENT']:
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('dashboard.index'))
    
    session_id = flask_session.get('guest_session_id')
    if not session_id:
        flash('Сессия не найдена', 'danger')
        return redirect(url_for('guest.login'))
    
    guest_session = GuestSession.query.get(session_id)
    if not guest_session:
        flash('Сессия не найдена', 'danger')
        return redirect(url_for('guest.login'))
    
    data = GuestService.get_guest_dashboard(guest_session)
    
    return render_template('guest/dashboard.html', data=data)

@guest_bp.route('/lesson/<int:lesson_id>')
@login_required
def lesson(lesson_id):
    """Страница занятия для гостя."""
    if current_user.role not in ['GUEST', 'STUDENT']:
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('dashboard.index'))
    
    lesson = Lesson.query.get_or_404(lesson_id)
    
    # Проверяем, что это занятие гостя
    session_id = flask_session.get('guest_session_id')
    guest_session = GuestSession.query.get(session_id) if session_id else None
    
    if not guest_session or guest_session.lesson_id != lesson.id:
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('guest.dashboard'))
    
    return render_template('guest/lesson.html', lesson=lesson)

@guest_bp.route('/logout')
def logout():
    logout_user()
    flask_session.pop('guest_code', None)
    flask_session.pop('guest_session_id', None)
    flash('Вы вышли из системы', 'info')
    return redirect(url_for('auth.login'))