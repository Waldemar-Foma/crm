from flask import Blueprint, jsonify, request
from flask_login import current_user

from app.api.decorators import api_protected
from app.services.push_service import PushService, ensure_table
from app.models.push_subscription import PushSubscription

push_api_bp = Blueprint('push_api', __name__)


@push_api_bp.route('/vapid-public-key', methods=['GET'])
@api_protected
def vapid_public_key():
    ensure_table()
    subscribed = PushSubscription.query.filter_by(user_id=current_user.id).first() is not None
    return jsonify({
        'publicKey': PushService.public_key(),
        'subscribed': subscribed,
    })


@push_api_bp.route('/subscribe', methods=['POST'])
@api_protected
def subscribe():
    ensure_table()
    payload = request.get_json(silent=True) or {}
    endpoint = payload.get('endpoint')
    existed = bool(endpoint and PushSubscription.query.filter_by(endpoint=endpoint).first())
    try:
        PushService.save(current_user.id, payload, request.headers.get('User-Agent'))
    except ValueError as error:
        return jsonify({'error': str(error)}), 400
    push_error = None
    if payload.get('notify') or not existed:
        push_error = PushService.send(
            current_user.id,
            'TutorDesk',
            'Браузерные уведомления включены',
            '/profile/',
        )
    return jsonify({'success': True, 'push_error': push_error})
