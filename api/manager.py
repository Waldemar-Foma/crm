from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import FunnelDaily, User
from datetime import datetime

manager_api_bp = Blueprint('manager_api', __name__)

@manager_api_bp.route('/funnel', methods=['POST'])
@login_required
def save_funnel():
    """Сохранение ежедневных данных воронки"""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        return jsonify({'error': 'Доступ запрещён'}), 403
    
    data = request.get_json()
    funnel_data = data.get('data', {})
    
    for date_str, values in funnel_data.items():
        try:
            date = datetime.strptime(date_str, '%Y-%m-%d').date()
        except (ValueError, TypeError):
            continue
        
        # Ищем существующую запись
        entry = FunnelDaily.query.filter_by(
            manager_id=current_user.id,
            date=date
        ).first()
        
        if entry:
            entry.responses = values.get('responses', 0)
            entry.read = values.get('read', 0)
            entry.answered = values.get('answered', 0)
            entry.costs = values.get('costs', 0)
        else:
            entry = FunnelDaily(
                manager_id=current_user.id,
                date=date,
                responses=values.get('responses', 0),
                read=values.get('read', 0),
                answered=values.get('answered', 0),
                costs=values.get('costs', 0)
            )
            db.session.add(entry)
    
    db.session.commit()
    return jsonify({'success': True})


@manager_api_bp.route('/funnel/<date>', methods=['GET'])
@login_required
def get_funnel(date):
    """Получение данных воронки за конкретный день"""
    try:
        target_date = datetime.strptime(date, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({'error': 'Неверный формат даты'}), 400
    
    entry = FunnelDaily.query.filter_by(
        manager_id=current_user.id,
        date=target_date
    ).first()
    
    if not entry:
        return jsonify({
            'date': date,
            'responses': 0,
            'read': 0,
            'answered': 0,
            'costs': 0
        })
    
    return jsonify({
        'date': date,
        'responses': entry.responses,
        'read': entry.read,
        'answered': entry.answered,
        'costs': entry.costs
    })


@manager_api_bp.route('/funnel/month/<int:year>/<int:month>', methods=['GET'])
@login_required
def get_monthly_funnel(year, month):
    """Получение всех данных воронки за месяц"""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        return jsonify({'error': 'Доступ запрещён'}), 403
    
    start_date = datetime(year, month, 1).date()
    if month == 12:
        end_date = datetime(year + 1, 1, 1).date()
    else:
        end_date = datetime(year, month + 1, 1).date()
    
    entries = FunnelDaily.query.filter(
        FunnelDaily.manager_id == current_user.id,
        FunnelDaily.date >= start_date,
        FunnelDaily.date < end_date
    ).all()
    
    result = []
    for entry in entries:
        result.append({
            'date': entry.date.strftime('%Y-%m-%d'),
            'responses': entry.responses,
            'read': entry.read,
            'answered': entry.answered,
            'costs': entry.costs
        })
    
    return jsonify({'data': result})


@manager_api_bp.route('/leaderboard', methods=['GET'])
@login_required
def get_leaderboard():
    """Рейтинг менеджеров (для конкурентного мониторинга)"""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        return jsonify({'error': 'Доступ запрещён'}), 403
    
    managers = User.query.filter_by(role='MANAGER', is_active=True).all()
    
    result = []
    for manager in managers:
        entries = FunnelDaily.query.filter_by(manager_id=manager.id).all()
        total_responses = sum(e.responses for e in entries)
        total_answered = sum(e.answered for e in entries)
        total_costs = sum(e.costs for e in entries)
        
        # Конверсия: Ответили / Отклики
        conversion = (total_answered / total_responses * 100) if total_responses > 0 else 0
        
        result.append({
            'id': manager.id,
            'name': manager.full_name,
            'responses': total_responses,
            'answered': total_answered,
            'costs': total_costs,
            'conversion': round(conversion, 1)
        })
    
    # Сортируем по конверсии (убывание)
    result.sort(key=lambda x: x['conversion'], reverse=True)
    
    return jsonify({'leaders': result})