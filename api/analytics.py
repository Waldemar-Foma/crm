from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app.models import SystemSettings

analytics_api_bp = Blueprint('analytics_api', __name__)

@analytics_api_bp.route('/tax', methods=['POST'])
@login_required
def update_tax():
    """Обновление налога для дерева заработка"""
    if current_user.role != 'DIRECTOR':
        return jsonify({'error': 'Доступ запрещён'}), 403
    
    data = request.get_json()
    tax = data.get('tax', 0)
    
    if tax is None or tax < 0:
        return jsonify({'error': 'Налог должен быть положительным числом'}), 400
    
    SystemSettings.set('tax_amount', str(tax))
    
    return jsonify({'success': True, 'tax': tax})


@analytics_api_bp.route('/tax', methods=['GET'])
@login_required
def get_tax():
    """Получение текущего налога"""
    if current_user.role != 'DIRECTOR':
        return jsonify({'error': 'Доступ запрещён'}), 403
    
    tax = SystemSettings.get_int('tax_amount', 0)
    return jsonify({'tax': tax})