from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import User
from datetime import datetime

profile_bp = Blueprint('profile', __name__)

@profile_bp.route('/')
@login_required
def index():
    """Страница профиля"""
    tab = request.args.get('tab', 'profile')
    return render_template('profile/index.html', tab=tab)


@profile_bp.route('/update-timezone', methods=['POST'])
@login_required
def update_timezone():
    """Обновление часового пояса через форму"""
    timezone = request.form.get('timezone')
    if not timezone:
        flash('Часовой пояс не указан', 'danger')
        return redirect(request.referrer or url_for('profile.index'))
    
    user = User.query.get(current_user.id)
    user.timezone = timezone
    db.session.commit()
    
    flash('Часовой пояс обновлён', 'success')
    return redirect(request.referrer or url_for('profile.index'))


@profile_bp.route('/sync-timezone', methods=['POST'])
@login_required
def sync_timezone():
    """Синхронизировать часовой пояс с устройством (через браузер)"""
    data = request.get_json()
    timezone = data.get('timezone')
    
    if not timezone:
        return jsonify({'success': False, 'error': 'Часовой пояс не указан'}), 400
    
    user = User.query.get(current_user.id)
    user.timezone = timezone
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Часовой пояс синхронизирован'})


@profile_bp.route('/requests')
@login_required
def manager_requests():
    """Страница запросов для менеджера/директора"""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('dashboard.index'))
    
    return render_template('profile/requests.html', title='Запросы на изменение')