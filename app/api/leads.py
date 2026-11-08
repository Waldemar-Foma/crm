from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import Lead, User, SubjectCatalog, Student
from app.models.enums import LeadStatus, LeadOutcome, Role, StudentStatus
from app.models.manager_code import ManagerInviteCode
from app.services.lead_service import LeadService
from app.services.balance_service import BalanceService
from app.services.rate_service import RateService
from app.services.guest_service import GuestService
from app.api.decorators import api_protected
from werkzeug.security import generate_password_hash
from datetime import datetime
from app.utils.datetime_utils import DateTimeUtils

leads_api_bp = Blueprint('leads_api', __name__)


@leads_api_bp.route('/', methods=['GET'])
@api_protected
def list_leads():
    """Список заявок."""
    if current_user.role not in (Role.MANAGER.value, Role.DIRECTOR.value):
        return jsonify({'error': 'Доступ запрещён'}), 403

    query = Lead.query
    if current_user.role == Role.MANAGER.value:
        query = query.filter_by(manager_id=current_user.id)

    query = query.order_by(Lead.created_at.desc())
    leads = query.all()

    return jsonify({
        'leads': [{
            'id': lead.id,
            'student_name': lead.student_name,
            'subject': lead.subject.full_name if lead.subject else None,
            'subject_abbr': lead.subject.abbreviation if lead.subject else None,
            'tutor_name': lead.tutor.full_name if lead.tutor else None,
            'client_price': lead.client_price,
            'tutor_rate': lead.tutor_rate_snapshot,
            'spread': lead.spread,
            'trial_status': lead.trial_status,
            'outcome': lead.outcome,
            'is_fixed': lead.is_fixed,
            'tariff': lead.tariff,
            'tariff_cost': lead.tariff_cost,
            'mode': lead.mode,
            'created_at': lead.created_at.isoformat() if lead.created_at else None,
            'trial_date': lead.trial_date.isoformat() if lead.trial_date else None,
        } for lead in leads]
    })


@leads_api_bp.route('/rate', methods=['GET'])
@api_protected
def get_rate():
    """Получить ставку репетитора по виду работы и предмету."""
    tutor_id = request.args.get('tutor_id', type=int)
    work_type = request.args.get('work_type')
    subject_id = request.args.get('subject_id', type=int)

    if not tutor_id or not work_type or not subject_id:
        return jsonify({'error': 'Не указаны параметры'}), 400

    rate = RateService.get_rate(tutor_id, work_type, subject_id)

    if rate == 0:
        return jsonify({
            'rate': 0,
            'error': 'Ставка не настроена для этого предмета'
        }), 200

    return jsonify({
        'rate': rate,
        'message': f'Ставка: {rate} ₽/час'
    }), 200

@leads_api_bp.route('/<int:lead_id>/guest-link', methods=['GET'])
@api_protected
def get_guest_link(lead_id):
    """Получить гостевую ссылку и код для заявки."""
    if current_user.role not in (Role.MANAGER.value, Role.DIRECTOR.value):
        return jsonify({'error': 'Доступ запрещён'}), 403

    lead = Lead.query.get_or_404(lead_id)

    if current_user.role == Role.MANAGER.value and lead.manager_id != current_user.id:
        return jsonify({'error': 'Заявка не принадлежит менеджеру'}), 403

    try:
        # GuestService сам создаёт урок, если его нет
        guest_link = GuestService.generate_guest_link(lead.id)
        guest_code = guest_link.split('code=')[1] if 'code=' in guest_link else None
    except Exception as e:
        return jsonify({'error': str(e)}), 400

    return jsonify({
        'success': True,
        'guest_link': guest_link,
        'guest_code': guest_code,
        'message': 'Приглашение готово!'
    })


@leads_api_bp.route('/', methods=['POST'])
@api_protected
def create_lead():
    """Создание заявки через LeadService."""
    if current_user.role != Role.MANAGER.value:
        return jsonify({'error': 'Доступ запрещён'}), 403

    data = request.get_json()

    if not data.get('student_phone') and not data.get('student_messenger') and \
       not data.get('parent_phone') and not data.get('parent_messenger'):
        return jsonify({'error': 'Необходим хотя бы один контакт'}), 400

    tutor = User.query.get(data.get('tutor_id'))
    if not tutor or tutor.role != Role.TUTOR.value:
        return jsonify({'error': 'Репетитор не найден'}), 400

    subject = SubjectCatalog.query.get(data.get('subject_id'))
    if not subject:
        return jsonify({'error': 'Предмет не найден'}), 400

    work_type = data.get('work_type')
    client_price = data.get('client_price')

    if not work_type or client_price is None:
        return jsonify({'error': 'Укажите work_type и client_price'}), 400

    trial_date = None
    if data.get('trial_date'):
        try:
            trial_date = DateTimeUtils.parse_wall(data['trial_date'])
        except ValueError:
            return jsonify({'error': 'Неверный формат trial_date'}), 400

    try:
        lead = LeadService.create_lead(
            manager_id=current_user.id,
            tutor_id=tutor.id,
            subject_id=subject.id,
            student_name=data.get('student_name'),
            work_type=work_type,
            client_price=int(client_price),
            tariff=data.get('tariff', 'RESPONSE'),
            tariff_cost=data.get('tariff_cost'),
            student_phone=data.get('student_phone'),
            parent_name=data.get('parent_name'),
            parent_phone=data.get('parent_phone'),
            student_messenger=data.get('student_messenger'),
            parent_messenger=data.get('parent_messenger'),
            who_pays=data.get('who_pays', 'parent'),
            trial_date=trial_date,
            mode=data.get('mode', 'FROM_IP'),
            tutor_display_name=data.get('tutor_display_name')
        )
        db.session.commit()
    except ValueError as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 400

    guest_link = None
    try:
        guest_link = GuestService.generate_guest_link(lead.id)
    except Exception:
        pass

    return jsonify({
        'id': lead.id,
        'message': 'Заявка создана',
        'guest_link': guest_link
    }), 201


@leads_api_bp.route('/<int:lead_id>', methods=['GET'])
@api_protected
def get_lead(lead_id):
    """Получить заявку по ID."""
    if current_user.role not in (Role.MANAGER.value, Role.DIRECTOR.value):
        return jsonify({'error': 'Доступ запрещён'}), 403

    lead = Lead.query.get_or_404(lead_id)

    if current_user.role == Role.MANAGER.value and lead.manager_id != current_user.id:
        return jsonify({'error': 'Заявка не принадлежит менеджеру'}), 403

    return jsonify({
        'id': lead.id,
        'student_name': lead.student_name,
        'student_phone': lead.student_phone,
        'student_messenger': lead.student_messenger,
        'parent_name': lead.parent_name,
        'parent_phone': lead.parent_phone,
        'parent_messenger': lead.parent_messenger,
        'who_pays': lead.who_pays,
        'subject': lead.subject.full_name if lead.subject else None,
        'subject_id': lead.subject_id,
        'work_type': lead.work_type,
        'tutor': lead.tutor.full_name if lead.tutor else None,
        'tutor_id': lead.tutor_id,
        'client_price': lead.client_price,
        'tutor_rate_snapshot': lead.tutor_rate_snapshot,
        'spread': lead.spread,
        'trial_date': lead.trial_date.isoformat() if lead.trial_date else None,
        'trial_status': lead.trial_status,
        'outcome': lead.outcome,
        'is_fixed': lead.is_fixed,
        'mode': lead.mode,
        'created_at': lead.created_at.isoformat() if lead.created_at else None,
    })


@leads_api_bp.route('/<int:lead_id>/status', methods=['PUT'])
@api_protected
def update_lead_status(lead_id):
    """Обновление статусов заявки."""
    if current_user.role != Role.MANAGER.value:
        return jsonify({'error': 'Доступ запрещён'}), 403

    lead = Lead.query.get_or_404(lead_id)

    if lead.manager_id != current_user.id:
        return jsonify({'error': 'Заявка не принадлежит менеджеру'}), 403

    if lead.is_fixed:
        return jsonify({'error': 'Заявка зафиксирована'}), 400

    data = request.get_json()
    trial_status = data.get('trial_status')
    outcome = data.get('outcome')

    # Валидация
    if outcome == LeadOutcome.AGREED.value and trial_status != LeadStatus.TRIAL_CONDUCTED.value:
        return jsonify({'error': 'Нельзя согласиться без проведённого пробного'}), 400

    if trial_status == LeadStatus.NEW.value and outcome and outcome != LeadOutcome.PENDING.value:
        return jsonify({'error': 'При ожидании пробного итог может быть только Ожидание'}), 400

    if trial_status == LeadStatus.TRIAL_NOT_CONDUCTED.value and outcome and outcome != LeadOutcome.REFUSED.value:
        return jsonify({'error': 'При непроведённом пробном итог может быть только Отказ'}), 400

    if trial_status:
        lead.trial_status = trial_status
    if outcome:
        lead.outcome = outcome
        if outcome == LeadOutcome.AGREED.value:
            lead.agreed_at = datetime.utcnow()

    lead.updated_at = datetime.utcnow()
    db.session.commit()

    return jsonify({'success': True, 'message': 'Статусы обновлены'})


@leads_api_bp.route('/<int:lead_id>/fix', methods=['POST'])
@api_protected
def fix_lead(lead_id):
    """Зафиксировать заявку."""
    if current_user.role not in (Role.MANAGER.value, Role.DIRECTOR.value):
        return jsonify({'error': 'Доступ запрещён'}), 403

    lead = Lead.query.get_or_404(lead_id)

    if lead.manager_id != current_user.id and current_user.role != Role.DIRECTOR.value:
        return jsonify({'error': 'Заявка не принадлежит менеджеру'}), 403

    if lead.is_fixed:
        return jsonify({'error': 'Заявка уже зафиксирована'}), 400

    lead.is_fixed = True
    lead.fixed_at = datetime.utcnow()
    lead.fixed_by = current_user.id

    db.session.commit()
    return jsonify({'success': True, 'message': 'Заявка зафиксирована'})


@leads_api_bp.route('/<int:lead_id>/convert', methods=['POST'])
@api_protected
def convert_lead(lead_id):
    """Конвертировать заявку в ученика."""
    if current_user.role not in (Role.MANAGER.value, Role.DIRECTOR.value):
        return jsonify({'error': 'Доступ запрещён'}), 403

    lead = Lead.query.get_or_404(lead_id)

    if lead.manager_id != current_user.id and current_user.role != Role.DIRECTOR.value:
        return jsonify({'error': 'Заявка не принадлежит менеджеру'}), 403

    if not lead.is_fixed:
        return jsonify({'error': 'Заявка не зафиксирована'}), 400

    if lead.trial_status != LeadStatus.TRIAL_CONDUCTED.value:
        return jsonify({'error': 'Требуется проведённое пробное'}), 400

    if lead.outcome != LeadOutcome.AGREED.value:
        return jsonify({'error': 'Требуется итог "Согласились"'}), 400

    if lead.student:
        return jsonify({'error': 'Заявка уже перенесена'}), 400

    try:
        # 1. Создаём Student + ClientWallet + StudentSubject
        student = BalanceService.create_student_from_lead(lead, current_user.id)

        # 2. Генерируем ManagerInviteCode
        invite_code = ManagerInviteCode.generate_code(manager_id=current_user.id)
        invite_code.student_id = student.id
        db.session.add(invite_code)

        # 3. Создаём аккаунт STUDENT
        student_user = User.query.filter_by(
            student_id=student.id,
            role=Role.STUDENT.value
        ).first()

        if not student_user:
            student_user = User(
                email=f'student_{student.id}@crm.local',
                password_hash=generate_password_hash('changeme'),
                full_name=student.full_name,
                role=Role.STUDENT.value,
                student_id=student.id,
                is_active=True
            )
            db.session.add(student_user)

        db.session.commit()
    except ValueError as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 400

    return jsonify({
        'success': True,
        'message': 'Ученик создан',
        'student_id': student.id,
        'family_code': student.family_access_code,
        'invite_code': invite_code.code,
        'student_user_email': student_user.email
    }), 201


@leads_api_bp.route('/users', methods=['GET'])
@login_required
def get_users():
    """Список пользователей для выбора."""
    if current_user.role not in (Role.MANAGER.value, Role.DIRECTOR.value):
        return jsonify({'error': 'Доступ запрещён'}), 403

    users = User.query.filter_by(is_active=True).all()

    return jsonify({
        'users': [{
            'id': u.id,
            'full_name': u.full_name,
            'email': u.email,
            'role': u.role,
            'role_name_ru': {
                'DIRECTOR': 'Руководитель',
                'MANAGER': 'Менеджер',
                'TUTOR': 'Репетитор',
                'STUDENT': 'Ученик',
                'GUEST': 'Гость',
                'HR': 'HR',
                'PARENT': 'Родитель'
            }.get(u.role, u.role)
        } for u in users]
    })


@leads_api_bp.route('/users', methods=['POST'])
@api_protected
def create_user_from_lead():
    """Создать нового пользователя (репетитора/менеджера/HR)."""
    if current_user.role not in (Role.MANAGER.value, Role.DIRECTOR.value):
        return jsonify({'error': 'Доступ запрещён'}), 403

    data = request.get_json()

    full_name = data.get('full_name')
    email = data.get('email')
    role = data.get('role')
    password = data.get('password', '123456')

    if not full_name or not email or not role:
        return jsonify({'error': 'Заполните все обязательные поля'}), 400

    allowed_roles = [Role.TUTOR.value, Role.MANAGER.value, Role.HR.value]
    if role not in allowed_roles:
        return jsonify({'error': f'Недопустимая роль. Допустимые: {", ".join(allowed_roles)}'}), 400

    existing = User.query.filter_by(email=email).first()
    if existing:
        return jsonify({'error': 'Пользователь с таким email уже существует'}), 400

    user = User(
        full_name=full_name,
        email=email,
        password_hash=generate_password_hash(password),
        role=role,
        is_active=True,
        manager_id=current_user.id if current_user.role == Role.MANAGER.value else None
    )

    if role == Role.TUTOR.value:
        user.subject = data.get('subject')
        user.hourly_rate = data.get('hourly_rate', 0)
        user.display_name = full_name
        user.timezone = 'Europe/Moscow'

    if role == Role.HR.value:
        user.hr_fixed_salary = data.get('hr_fixed_salary', 0)
        user.hr_bonus_per_task = data.get('hr_bonus_per_task', 0)

    db.session.add(user)
    db.session.commit()

    return jsonify({
        'success': True,
        'message': f'Пользователь {full_name} создан',
        'user': {
            'id': user.id,
            'full_name': user.full_name,
            'email': user.email,
            'role': user.role
        }
    }), 201