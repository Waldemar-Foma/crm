"""Страница руководителя: задания, акты и оплата в Консоль.Про."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta

from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user

from app.models import User
from app import db
from app.models.console_payout import ConsoleWeeklyTask
from app.models.enums import ConsoleTaskStatus
from app.services.console_api_client import ConsoleApiClient, ConsoleApiError
from app.utils.csrf import CSRFProtection

console_bp = Blueprint('console_desk', __name__)

ROLE_LABELS = {
    'TUTOR': 'Репетитор',
    'MANAGER': 'Менеджер',
    'HR': 'HR',
}


def _director_only():
    if current_user.role != 'DIRECTOR':
        flash('Консоль.Про ведёт только руководитель', 'danger')
        return redirect(url_for('dashboard.index'))
    return None


def _quiet_network_error(exc):
    text = str(exc).lower()
    return 'timed out' in text or 'сетевая ошибка' in text


def _client():
    client = ConsoleApiClient()
    # Одно число: и соединение, и ответ. Короткий connect обрывал чтение через 5 с.
    client.request_timeout = 60
    client.max_retries = 1
    return client


def _rows(payload):
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return []
    for key in ('items', 'collection', 'tasks', 'acts', 'data', 'contractors', 'result'):
        value = payload.get(key)
        if isinstance(value, list):
            return value
    return []


def _staff():
    users = User.query.filter(
        User.role.in_(['TUTOR', 'MANAGER', 'HR']),
        User.is_active == True,
    ).order_by(User.role, User.full_name).all()
    return users


def _snapshot(state_code=None):
    """Четыре запроса к Консоли уходят сразу при открытии страницы, параллельно."""
    errors = []
    client = _client()
    print('Консоль.Про: запрос health, номинальный счёт, акты, задания', flush=True)
    jobs = {
        'Связь': client.health,
        'Номинальный счёт': client.get_nominal_balance,
        'Акты': client.list_acts,
        'Задания': lambda: client.filter_tasks(state_code or None),
    }
    results = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        future_map = {pool.submit(fn): label for label, fn in jobs.items()}
        for future in as_completed(future_map):
            label = future_map[future]
            try:
                results[label] = future.result()
            except ConsoleApiError as exc:
                if not _quiet_network_error(exc):
                    errors.append(f'{label}: {exc}')
            except Exception as exc:
                if not _quiet_network_error(exc):
                    errors.append(f'{label}: {exc}')
    health = results.get('Связь') or {}
    nominal = results.get('Номинальный счёт')
    acts_raw = results.get('Акты')
    tasks_raw = results.get('Задания')
    balance = None
    if isinstance(nominal, dict):
        for key in ('balance', 'amount', 'available', 'available_balance'):
            if nominal.get(key) is not None:
                balance = nominal.get(key)
                break
    return {
        'health': health if isinstance(health, dict) else {},
        'balance': balance,
        'acts': _rows(acts_raw)[:100],
        'tasks': _rows(tasks_raw)[:100],
        'errors': errors,
        'staff': _staff(),
        'local_tasks': ConsoleWeeklyTask.query.order_by(
            ConsoleWeeklyTask.created_at.desc()
        ).limit(30).all(),
        'state_code': state_code or '',
        'tomorrow': date.today() + timedelta(days=1),
        'day_after': date.today() + timedelta(days=2),
        'role_labels': ROLE_LABELS,
    }


@console_bp.route('/')
@login_required
def index():
    denied = _director_only()
    if denied:
        return denied
    try:
        _client()
    except ConsoleApiError as exc:
        flash(str(exc), 'danger')
        return render_template(
            'console/index.html',
            title='Консоль.Про',
            offline=True,
            staff=_staff(),
            role_labels=ROLE_LABELS,
            tasks=[],
            acts=[],
            local_tasks=[],
            errors=[],
            health={},
            balance=None,
            state_code='',
            tomorrow=date.today() + timedelta(days=1),
            day_after=date.today() + timedelta(days=2),
        )
    data = _snapshot(request.args.get('state') or None)
    data['offline'] = False
    data['title'] = 'Консоль.Про'
    return render_template('console/index.html', **data)


@console_bp.route('/tasks', methods=['POST'])
@login_required
@CSRFProtection.require_csrf
def create_task():
    denied = _director_only()
    if denied:
        return denied
    user = User.query.get_or_404(request.form.get('user_id', type=int))
    if user.role not in ROLE_LABELS:
        flash('Задание Консоли можно выдать репетитору, менеджеру или HR', 'danger')
        return redirect(url_for('console_desk.index'))
    title = (request.form.get('title') or '').strip()
    since = request.form.get('since_date') or ''
    upto = request.form.get('upto_date') or ''
    quantity = request.form.get('quantity', type=int) or 1
    price = request.form.get('price', type=int) or 0
    comment = (request.form.get('company_comment') or '').strip()
    if not title or not since or not upto:
        flash('Нужны название и даты задания', 'danger')
        return redirect(url_for('console_desk.index'))
    if since < (date.today() + timedelta(days=1)).isoformat():
        flash('Консоль не принимает задание задним числом: начало — не раньше завтра', 'danger')
        return redirect(url_for('console_desk.index'))
    if quantity < 1 or price * quantity < 100:
        flash('Количество от 1, сумма задания не меньше 100 ₽', 'danger')
        return redirect(url_for('console_desk.index'))
    try:
        client = _client()
        contractor = client.get_contractor_by_phone(user.phone or '')
        if not contractor:
            flash(f'В Консоли нет исполнителя с телефоном {user.phone or "—"}', 'danger')
            return redirect(url_for('console_desk.index'))
        if contractor.get('moi_nalog_status') not in (None, 'ok', 'OK'):
            flash('Статус самозанятого в Консоли не ok, задание не создано', 'danger')
            return redirect(url_for('console_desk.index'))
        created = client.create_task(
            contractor_id=str(contractor.get('id')),
            title=title,
            since_date=since,
            upto_date=upto,
            price=price,
            quantity=quantity,
            estimated_amount=price * quantity,
            unit='час',
            company_comment=comment or f'CRM: {ROLE_LABELS[user.role]} {user.full_name}',
            phone=user.phone or None,
        )
        remote_id = str((created or {}).get('id') or (created or {}).get('task_id') or '')
        if user.role == 'TUTOR' and remote_id:
            db.session.add(ConsoleWeeklyTask(
                tutor_id=user.id,
                week_start=date.fromisoformat(since),
                week_end=date.fromisoformat(upto),
                reserve_task_id=remote_id,
                status=ConsoleTaskStatus.RESERVED.value,
            ))
            db.session.commit()
        flash(f'Черновик задания создан: {remote_id or created}', 'success')
    except ConsoleApiError as exc:
        flash(str(exc), 'danger')
    return redirect(url_for('console_desk.index'))


@console_bp.route('/tasks/<task_id>/<action>', methods=['POST'])
@login_required
@CSRFProtection.require_csrf
def task_action(task_id, action):
    denied = _director_only()
    if denied:
        return denied
    try:
        client = _client()
        if action == 'submit':
            result = client.submit_task(task_id)
            flash((result or {}).get('message') or 'Задание опубликовано', 'success')
        elif action == 'accept':
            client.accept_task(task_id)
            flash('Результат принят', 'success')
        elif action == 'reject':
            client.reject_task(task_id)
            flash('Результат отклонён', 'success')
        elif action == 'revoke':
            client.revoke_task(task_id)
            flash('Задание отозвано', 'success')
        elif action == 'finalize':
            act_date = request.form.get('date') or date.today().isoformat()
            result = client.finalize_task(task_id, act_date)
            flash((result or {}).get('message') or 'Акт по заданию создан', 'success')
        else:
            flash('Неизвестное действие', 'danger')
    except ConsoleApiError as exc:
        flash(str(exc), 'danger')
    return redirect(url_for('console_desk.index'))


@console_bp.route('/duties/<duty_id>', methods=['POST'])
@login_required
@CSRFProtection.require_csrf
def update_duty(duty_id):
    denied = _director_only()
    if denied:
        return denied
    quantity = request.form.get('quantity', type=int) or 1
    price = request.form.get('price', type=int)
    if quantity < 1:
        flash('Количество не меньше 1', 'danger')
        return redirect(url_for('console_desk.index'))
    duty = {
        'measure': (request.form.get('measure') or 'час').strip() or 'час',
        'title': (request.form.get('title') or '').strip(),
        'price': price,
    }
    try:
        _client().update_duty_quantity(duty_id, quantity, price if price else None, duty=duty)
        flash('Объём услуги обновлён', 'success')
    except ConsoleApiError as exc:
        flash(str(exc), 'danger')
    return redirect(url_for('console_desk.index'))


@console_bp.route('/acts/<act_id>/<action>', methods=['POST'])
@login_required
@CSRFProtection.require_csrf
def act_action(act_id, action):
    denied = _director_only()
    if denied:
        return denied
    try:
        client = _client()
        if action == 'sign':
            client.sign_act(act_id)
            flash('Акт подписан компанией', 'success')
        elif action == 'pay':
            client.pay_act(act_id)
            flash('Оплата акта отправлена', 'success')
        elif action == 'annul':
            comment = (request.form.get('comment') or '').strip()
            if len(comment) < 10:
                flash('Для аннулирования нужен комментарий от 10 символов', 'danger')
                return redirect(url_for('console_desk.index'))
            client.annul_act(act_id, comment)
            flash('Акт аннулирован', 'success')
        else:
            flash('Неизвестное действие', 'danger')
    except ConsoleApiError as exc:
        flash(str(exc), 'danger')
    return redirect(url_for('console_desk.index'))


@console_bp.route('/acts/<act_id>/pdf')
@login_required
def act_pdf(act_id):
    denied = _director_only()
    if denied:
        return denied
    try:
        payload = _client().get_act_url(act_id)
    except ConsoleApiError as exc:
        flash(str(exc), 'danger')
        return redirect(url_for('console_desk.index'))
    url = ''
    if isinstance(payload, dict):
        url = payload.get('url') or payload.get('pdf_url') or ''
    if not url:
        flash('Консоль не вернула ссылку на акт', 'danger')
        return redirect(url_for('console_desk.index'))
    return redirect(url)
