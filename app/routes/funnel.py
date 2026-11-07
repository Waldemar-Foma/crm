from flask import Blueprint, render_template, request, jsonify, flash, redirect, url_for
from flask_login import login_required, current_user
from app.services.funnel_service import FunnelService
from app.services.unit_economics_service import UnitEconomicsService
from app.models import User
from app.models.enums import Role

funnel_bp = Blueprint('funnel', __name__)

@funnel_bp.route('/')
@login_required
def index():
    if current_user.role not in [Role.DIRECTOR.value, Role.MANAGER.value]:
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('dashboard.index'))
    
    managers = User.query.filter_by(role=Role.MANAGER.value, is_active=True).all()
    
    return render_template('funnel/index.html', managers=managers)

@funnel_bp.route('/api/data')
@login_required
def get_funnel_data():
    manager_id = request.args.get('manager_id', type=int)
    month = request.args.get('month')
    
    if current_user.role == Role.MANAGER.value:
        manager_id = current_user.id
    
    data = FunnelService.get_funnel_data(manager_id=manager_id, month=month)
    
    return jsonify(data)

@funnel_bp.route('/api/save-day', methods=['POST'])
@login_required
def save_day_data():
    if current_user.role not in [Role.MANAGER.value, Role.DIRECTOR.value]:
        return jsonify({'error': 'Доступ запрещён'}), 403
    
    data = request.get_json()
    
    day_date = data.get('date')
    responses = data.get('responses', 0)
    read = data.get('read', 0)
    answered = data.get('answered', 0)
    costs = data.get('costs', 0)
    
    if not day_date:
        return jsonify({'error': 'Дата не указана'}), 400
    
    from datetime import datetime
    
    day_date = datetime.strptime(day_date, '%Y-%m-%d').date()
    
    daily = FunnelDaily.query.filter_by(
        manager_id=current_user.id,
        date=day_date
    ).first()
    
    if not daily:
        daily = FunnelDaily(
            manager_id=current_user.id,
            date=day_date
        )
        db.session.add(daily)
    
    daily.responses = responses
    daily.read = read
    daily.answered = answered
    daily.costs = costs
    
    db.session.commit()
    
    return jsonify({'success': True})
