from flask import Blueprint, request, jsonify, current_app
from app import db
from app.services.tochka_service import TochkaService
from app.utils.webhook_utils import webhook_required
from datetime import datetime
import json
import logging

logger = logging.getLogger(__name__)

webhooks_bp = Blueprint('webhooks', __name__)


# ============================================================
# ТОЧКА БАНК
# ============================================================

@webhooks_bp.route('/tochka', methods=['POST'])
@webhook_required
def tochka_webhook():
    """
    Вебхук от эквайринга Точка Банка.
    
    Идемпотентный: повторные вызовы не зачисляют средства дважды.
    Обрабатывает статусы: PAID, FAILED, EXPIRED.
    """
    data = request.get_json(silent=True)

    if not data:
        logger.warning("Tochka webhook: empty payload")
        return jsonify({'error': 'Empty payload'}), 400

    payment_id = data.get('payment_id')
    status = data.get('status')

    logger.info(f"Tochka webhook received: payment_id={payment_id}, status={status}")

    if not payment_id or not status:
        logger.warning(f"Tochka webhook: missing fields: {data}")
        return jsonify({'error': 'Missing payment_id or status'}), 400

    try:
        result = TochkaService.handle_webhook(data)
        logger.info(f"Tochka webhook processed: {result}")
        return jsonify(result), 200

    except ValueError as e:
        logger.error(f"Tochka webhook validation error: {e}")
        return jsonify({'error': str(e)}), 400

    except Exception as e:
        logger.error(f"Tochka webhook unexpected error: {e}", exc_info=True)
        return jsonify({'error': 'Internal server error'}), 500


@webhooks_bp.route('/tochka/acquiring', methods=['POST'])
def tochka_acquiring_webhook():
    """
    Вебхук интернет-эквайринга Точки.
    Тело — JWT или JSON события acquiringInternetPayment.
    Зачисление только если operationId / paymentLinkId есть в наших счетах.
    Повтор идемпотентен.
    """
    raw = request.get_data() or b''
    parsed = TochkaService.parse_incoming_webhook(raw, request.get_json(silent=True))
    if not parsed.get('payment_id') and not parsed.get('operation_id'):
        return jsonify({'error': 'Нет paymentLinkId или operationId'}), 400
    if not parsed.get('status'):
        return jsonify({'status': 'ignored'}), 200
    try:
        result = TochkaService.handle_webhook(parsed)
        db.session.commit()
        return jsonify(result), 200
    except ValueError as e:
        db.session.rollback()
        logger.warning('Tochka acquiring webhook: %s', e)
        return jsonify({'error': str(e)}), 400


@webhooks_bp.route('/tochka/test', methods=['POST'])
def test_tochka_webhook():
    """Тестовый эндпоинт для генерации подписи (для Qt6-эмулятора)."""
    from app.utils.webhook_utils import generate_webhook_signature

    data = request.get_json()
    if not data:
        return jsonify({'error': 'No data provided'}), 400

    secret = current_app.config.get('WEBHOOK_SECRET')
    if not secret:
        return jsonify({'error': 'Webhook secret not configured'}), 500

    body = request.get_data()
    signature = generate_webhook_signature(body, secret)

    return jsonify({
        'signature': signature,
        'secret': secret,
        'message': 'Use this signature in X-Webhook-Signature header',
        'curl_example': (
            f'curl -X POST http://localhost:5000/api/webhooks/tochka \\\n'
            f'  -H "X-Webhook-Signature: {signature}" \\\n'
            f'  -H "X-Webhook-Timestamp: {int(datetime.utcnow().timestamp())}" \\\n'
            f'  -H "Content-Type: application/json" \\\n'
            f'  -d \'{json.dumps(data)}\''
        )
    })


@webhooks_bp.route('/health', methods=['GET'])
def health():
    """Health check для вебхуков."""
    return jsonify({'status': 'ok', 'service': 'webhooks', 'provider': 'tochka'})


# ============================================================
# КОНСОЛЬ.ПРО
# ============================================================
#
# События от Консоли (details.id):
#   - workflow.submit_tasks     — id задания
#   - workflow.revoke_tasks     — id задания
#   - workflow.check_in_tasks   — id задания
#   - workflow.accept_tasks     — id задания
#   - workflow.reject_tasks     — id задания
#   - workflow.finalize_tasks   — id акта
#
# Про назначение исполнителя, подписание договора, подписание и оплату
# акта событий НЕТ. Эти статусы CRM получает опросом:
#   GET /workflow/tasks/{id}
#   GET /v2/acts?updated_at_from=...
#
# Обработчик идемпотентный: повторный вызов не создаёт дублей
# и всё равно возвращает 200, чтобы Консоль не ретраила бесконечно.

# Простая идемпотентность в памяти процесса: set уже обработанных (action, id).
# При рестарте — сбрасывается, но это безопасно: повторная обработка не ломает
# состояние (см. обработчики ниже).
_CONSOLE_SEEN_EVENTS: set[tuple[str, str]] = set()


def _is_console_ip_allowed() -> bool:
    """Проверяет IP из белого списка (X-Forwarded-For, X-Real-IP, remote_addr)."""
    allowed = current_app.config.get('CONSOLE_WEBHOOK_ALLOWED_IPS') or []
    if not allowed:
        logger.warning('CONSOLE_WEBHOOK_ALLOWED_IPS пуст — пропускаем любой IP')
        return True

    # За прокси
    forwarded = request.headers.get('X-Forwarded-For')
    if forwarded:
        client_ip = forwarded.split(',')[0].strip()
    else:
        client_ip = request.headers.get('X-Real-IP') or request.remote_addr

    return client_ip in allowed


def _console_process_submit(task_id: str) -> dict:
    """Задание опубликовано: подтверждаем статус в БД (без изменений)."""
    from app.models.console_payout import ConsoleWeeklyTask
    from app.models.enums import ConsoleTaskStatus

    task = ConsoleWeeklyTask.query.filter_by(reserve_task_id=task_id).first()
    if not task:
        return {'status': 'not_found', 'task_id': task_id}

    if task.status == ConsoleTaskStatus.RESERVED.value:
        # уже в ожидании отклика — ничего не меняем
        pass

    return {'status': 'ok', 'task_id': task_id, 'task_status': task.status}


def _console_process_revoke(task_id: str) -> dict:
    """Компания отозвала задание."""
    from app.models.console_payout import ConsoleWeeklyTask
    from app.models.enums import ConsoleTaskStatus

    task = ConsoleWeeklyTask.query.filter_by(reserve_task_id=task_id).first()
    if not task:
        return {'status': 'not_found', 'task_id': task_id}

    if task.status != ConsoleTaskStatus.CANCELLED.value:
        task.status = ConsoleTaskStatus.CANCELLED.value
        db.session.commit()
    return {'status': 'revoked', 'task_id': task_id}


def _console_process_check_in(task_id: str) -> dict:
    """Отмечено начало работы — фиксируем в лог, статус оставляем."""
    return {'status': 'ok', 'task_id': task_id}


def _console_process_accept(task_id: str) -> dict:
    """Компания приняла результат."""
    from app.models.console_payout import ConsoleWeeklyTask
    from app.models.enums import ConsoleTaskStatus

    task = ConsoleWeeklyTask.query.filter_by(reserve_task_id=task_id).first()
    if not task:
        return {'status': 'not_found', 'task_id': task_id}

    if task.status not in (
        ConsoleTaskStatus.EXPANDED.value,
        ConsoleTaskStatus.CONFIRMED.value,
        ConsoleTaskStatus.PAID.value,
    ):
        task.status = ConsoleTaskStatus.EXPANDED.value
        db.session.commit()
    return {'status': 'accepted', 'task_id': task_id}


def _console_process_reject(task_id: str) -> dict:
    """Компания отклонила результат."""
    from app.models.console_payout import ConsoleWeeklyTask
    from app.models.enums import ConsoleTaskStatus

    task = ConsoleWeeklyTask.query.filter_by(reserve_task_id=task_id).first()
    if not task:
        return {'status': 'not_found', 'task_id': task_id}

    if task.status != ConsoleTaskStatus.CANCELLED.value:
        task.status = ConsoleTaskStatus.CANCELLED.value
        db.session.commit()
    return {'status': 'rejected', 'task_id': task_id}


def _console_process_finalize(act_id: str, contractor_id: str = None) -> dict:
    """
    Создан акт по заданию.
    details.id = act_id, есть contractor_id.
    Найти задачу по additional_task_id нельзя (там ещё нет акта),
    поэтому связку «задание ↔ акт» оставляем на reconcile (он вызывается раньше).
    """
    return {'status': 'ok', 'act_id': act_id, 'contractor_id': contractor_id}


# Карта обработчиков
_CONSOLE_HANDLERS = {
    'workflow.submit_tasks': lambda d: _console_process_submit(str(d.get('id'))),
    'workflow.revoke_tasks': lambda d: _console_process_revoke(str(d.get('id'))),
    'workflow.check_in_tasks': lambda d: _console_process_check_in(str(d.get('id'))),
    'workflow.accept_tasks': lambda d: _console_process_accept(str(d.get('id'))),
    'workflow.reject_tasks': lambda d: _console_process_reject(str(d.get('id'))),
    'workflow.finalize_tasks': lambda d: _console_process_finalize(
        str(d.get('id')), str(d.get('contractor_id') or '')
    ),
}


@webhooks_bp.route('/console', methods=['POST'])
def console_webhook():
    """
    Вебхук от Консоль.Про.

    Требования:
      - белый список IP (CONSOLE_WEBHOOK_ALLOWED_IPS);
      - идемпотентность (повторный вызов возвращает 200);
      - формат: {"details": {"id": ..., "state_code": ...},
                 "manifest": {"action_cipher": ...}}.
    """
    if not _is_console_ip_allowed():
        logger.warning(
            'Console webhook: IP %s не в белом списке (remote=%s, XFF=%s)',
            request.remote_addr,
            request.remote_addr,
            request.headers.get('X-Forwarded-For'),
        )
        return jsonify({'error': 'Forbidden'}), 403

    data = request.get_json(silent=True)
    if not data:
        return jsonify({'error': 'Empty payload'}), 400

    details = data.get('details') or {}
    manifest = data.get('manifest') or {}
    action = manifest.get('action_cipher')
    entity_id = details.get('id')

    if not action or entity_id is None:
        logger.warning('Console webhook: bad payload: %s', data)
        return jsonify({'error': 'Missing details.id or manifest.action_cipher'}), 400

    event_key = (action, str(entity_id))
    if event_key in _CONSOLE_SEEN_EVENTS:
        logger.info('Console webhook: duplicate event %s — skip', event_key)
        return jsonify({'status': 'duplicate'}), 200

    handler = _CONSOLE_HANDLERS.get(action)
    if not handler:
        logger.info('Console webhook: unknown action %s (id=%s)', action, entity_id)
        _CONSOLE_SEEN_EVENTS.add(event_key)
        return jsonify({'status': 'ignored', 'action': action}), 200

    try:
        result = handler(details)
    except Exception as e:
        logger.error('Console webhook: error on %s: %s', action, e, exc_info=True)
        # НЕ добавляем в seen, чтобы Консоль могла повторить
        return jsonify({'error': 'Internal error'}), 500

    _CONSOLE_SEEN_EVENTS.add(event_key)
    logger.info('Console webhook: %s → %s', action, result)
    return jsonify(result), 200


@webhooks_bp.route('/console/health', methods=['GET'])
def console_health():
    """Health check для вебхука Консоли."""
    return jsonify({
        'status': 'ok',
        'service': 'webhooks',
        'provider': 'console',
        'allowed_ips_count': len(current_app.config.get('CONSOLE_WEBHOOK_ALLOWED_IPS') or []),
    })