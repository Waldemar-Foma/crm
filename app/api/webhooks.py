from flask import Blueprint, request, jsonify, current_app
from app import db
from app.services.tochka_service import TochkaService, TochkaSignatureError
import logging

logger = logging.getLogger(__name__)

webhooks_bp = Blueprint('webhooks', __name__)


# ============================================================
# ТОЧКА БАНК
# ============================================================

def _tochka_verified_webhook():
    """
    Тело — JWT RS256 (text/plain), как в документации Точки.
    JSON со статусом оплаты не подтверждает платёж.
    """
    raw = request.get_data() or b''
    token = raw.decode('utf-8', errors='replace').strip().strip('"')
    try:
        claims = TochkaService.verify_webhook_jwt(token)
        parsed = TochkaService.claims_to_payment(claims)
    except TochkaSignatureError as e:
        logger.warning('Tochka webhook rejected: %s', e)
        return jsonify({'error': 'Подпись вебхука не подтверждена'}), 401
    if not parsed.get('payment_id') and not parsed.get('operation_id'):
        return jsonify({'status': 'ignored', 'reason': 'no_payment_reference'}), 200
    try:
        result = TochkaService.handle_webhook(parsed, verified=True)
        logger.info('Tochka webhook processed: %s', result.get('status'))
        return jsonify(result), 200
    except TochkaSignatureError as e:
        db.session.rollback()
        logger.warning('Tochka webhook unsigned: %s', e)
        return jsonify({'error': 'Подпись вебхука не подтверждена'}), 401
    except Exception as e:
        db.session.rollback()
        logger.error('Tochka webhook error: %s', e, exc_info=True)
        return jsonify({'error': 'Internal server error'}), 500


@webhooks_bp.route('/tochka', methods=['POST'])
def tochka_webhook():
    """Вебхук эквайринга. Подтверждение только после проверки JWT Точки."""
    return _tochka_verified_webhook()


@webhooks_bp.route('/tochka/acquiring', methods=['POST'])
def tochka_acquiring_webhook():
    """Тот же проверенный вебхук acquiringInternetPayment."""
    return _tochka_verified_webhook()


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
        logger.error('CONSOLE_WEBHOOK_ALLOWED_IPS пуст — вебхук отклонён')
        return False

    remote = request.remote_addr
    if remote in allowed:
        return True
    # X-Forwarded-For учитываем только если прямой адрес — внутренний прокси.
    if remote and (remote.startswith('10.') or remote.startswith('127.') or remote.startswith('192.168.') or remote == '::1'):
        forwarded = (request.headers.get('X-Forwarded-For') or '').split(',')[0].strip()
        client_ip = forwarded or request.headers.get('X-Real-IP')
        return bool(client_ip and client_ip in allowed)
    return False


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