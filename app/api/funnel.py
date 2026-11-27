from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import FunnelDaily, Lead, User
from app.models.enums import LeadStatus, LeadOutcome
from app.api.decorators import api_protected
from datetime import datetime, date, timedelta

funnel_api_bp = Blueprint('funnel_api', __name__)

@funnel_api_bp.route('/data', methods=['GET'])
@api_protected
def get_funnel_data():
    """Получить данные воронки."""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        return jsonify({'error': 'Доступ запрещён'}), 403
    
    manager_id = request.args.get('manager_id', type=int)
    month_str = request.args.get('month')
    
    # Определяем месяц
    if month_str:
        month = datetime.strptime(month_str, '%Y-%m').date()
    else:
        today = date.today()
        month = today.replace(day=1)
    
    # Если менеджер - показываем только его данные
    if current_user.role == 'MANAGER':
        manager_id = current_user.id
    
    # Начало и конец месяца
    if month.month == 12:
        next_month = month.replace(year=month.year + 1, month=1)
    else:
        next_month = month.replace(month=month.month + 1)
    
    # Получаем данные по дням
    query = FunnelDaily.query.filter(
        FunnelDaily.date >= month,
        FunnelDaily.date < next_month
    )
    
    if manager_id:
        query = query.filter_by(manager_id=manager_id)
    
    daily_data = query.all()
    
    # Получаем заявки за месяц
    lead_query = Lead.query.filter(
        Lead.created_at >= month,
        Lead.created_at < next_month
    )
    
    if manager_id:
        lead_query = lead_query.filter_by(manager_id=manager_id)
    
    leads = lead_query.all()
    
    # Формируем данные по дням
    days_data = []
    for day in range(1, (next_month - month).days + 1):
        current_date = month + timedelta(days=day - 1)
        
        daily = next((d for d in daily_data if d.date == current_date), None)
        
        day_leads = [l for l in leads if l.created_at and l.created_at.date() == current_date]
        
        trial_count = sum(1 for l in day_leads if l.trial_status == LeadStatus.TRIAL_CONDUCTED.value)
        regular_count = sum(1 for l in day_leads if l.outcome == LeadOutcome.AGREED.value)
        
        days_data.append({
            'date': current_date.isoformat(),
            'week_num': (current_date - month).days // 7 + 1,
            'responses': daily.responses if daily else 0,
            'read': daily.read if daily else 0,
            'answered': daily.answered if daily else 0,
            'trial': trial_count,
            'regular': regular_count,
            'costs': daily.costs if daily else 0
        })
    
    # Итоги
    total = {
        'responses': sum(d['responses'] for d in days_data),
        'read': sum(d['read'] for d in days_data),
        'answered': sum(d['answered'] for d in days_data),
        'trial': sum(d['trial'] for d in days_data),
        'regular': sum(d['regular'] for d in days_data),
        'costs': sum(d['costs'] for d in days_data)
    }
    
    # Конверсии
    conversions = {}
    if total['responses'] > 0:
        conversions = {
            'read_rate': round(total['read'] / total['responses'] * 100, 1),
            'answered_rate': round(total['answered'] / total['responses'] * 100, 1),
            'trial_rate': round(total['trial'] / total['responses'] * 100, 1),
            'regular_rate': round(total['regular'] / total['responses'] * 100, 1)
        }
    
    return jsonify({
        'days': days_data,
        'total': total,
        'conversions': conversions,
        'month': month.isoformat()
    })

@funnel_api_bp.route('/save-day', methods=['POST'])
@api_protected
def save_day_data():
    """Сохранить данные за день."""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        return jsonify({'error': 'Доступ запрещён'}), 403
    
    data = request.get_json()
    
    date_str = data.get('date')
    if not date_str:
        return jsonify({'error': 'Дата не указана'}), 400
    
    day_date = datetime.strptime(date_str, '%Y-%m-%d').date()
    
    # Если менеджер - сохраняем для него
    manager_id = current_user.id if current_user.role == 'MANAGER' else data.get('manager_id')
    
    if not manager_id:
        return jsonify({'error': 'Менеджер не указан'}), 400
    
    # Ищем существующую запись
    daily = FunnelDaily.query.filter_by(
        manager_id=manager_id,
        date=day_date
    ).first()
    
    if not daily:
        daily = FunnelDaily(
            manager_id=manager_id,
            date=day_date
        )
        db.session.add(daily)
    
    # Обновляем поля
    if 'responses' in data:
        daily.responses = data['responses']
    if 'read' in data:
        daily.read = data['read']
    if 'answered' in data:
        daily.answered = data['answered']
    if 'costs' in data:
        daily.costs = data['costs']
    
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Данные сохранены'})