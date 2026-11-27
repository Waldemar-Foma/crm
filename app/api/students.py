from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import Student, StudentSubject, SubjectCatalog, User
from app.models.enums import Role, StudentStatus, WorkType
from app.api.decorators import api_protected
from app.services.balance_service import BalanceService
from app.utils.permissions import user_can_access_student

students_api_bp = Blueprint('students_api', __name__)


def _subject_payload(row: StudentSubject, include_money: bool) -> dict:
    payload = {
        'id': row.id,
        'subject_id': row.subject_id,
        'subject_name': row.subject.full_name if row.subject else None,
        'tutor_id': row.tutor_id,
        'tutor_name': row.tutor.full_name if row.tutor else None,
        'work_type': row.work_type,
        'is_active': row.is_active,
    }
    if include_money:
        payload.update({
            'client_price': row.client_price,
            'tutor_rate_snapshot': row.tutor_rate_snapshot,
            'spread': row.spread,
        })
    return payload


@students_api_bp.route('/', methods=['GET'])
@login_required
def list_students():
    """Список учеников с пагинацией."""
    if current_user.role == Role.DIRECTOR.value:
        query = Student.query
    elif current_user.role == Role.MANAGER.value:
        query = Student.query.filter_by(manager_id=current_user.id)
    elif current_user.role == Role.TUTOR.value:
        query = Student.query.join(StudentSubject).filter(
            StudentSubject.tutor_id == current_user.id
        ).distinct()
    elif current_user.role in (Role.STUDENT.value, Role.PARENT.value) and current_user.student_id:
        query = Student.query.filter_by(id=current_user.student_id)
    else:
        return jsonify({'students': [], 'pagination': {}})

    query = query.order_by(Student.id)

    from app.utils.pagination import Pagination
    pagination = Pagination.from_query(query)

    return jsonify(pagination.to_dict(
        items_func=lambda s: {
            'id': s.id,
            'full_name': s.full_name,
            'status': s.status,
            'source': s.source,
            'subjects_count': len(s.subjects),
        }
    ))


@students_api_bp.route('/<int:student_id>')
@login_required
def get_student(student_id):
    if not user_can_access_student(current_user, student_id):
        return jsonify({'error': 'Доступ запрещён'}), 403
    student = Student.query.get_or_404(student_id)
    include_money = current_user.role in (Role.DIRECTOR.value, Role.MANAGER.value)
    include_contacts = include_money
    payload = {
        'id': student.id,
        'full_name': student.full_name,
        'status': student.status,
        'source': student.source,
        'grade': student.grade,
        'manager_id': student.manager_id,
        'subjects': [_subject_payload(row, include_money) for row in student.subjects],
    }
    if include_contacts:
        payload.update({
            'email': student.email,
            'phone': student.phone,
            'messenger': student.messenger,
            'parent_name': student.parent_name,
            'parent_phone': student.parent_phone,
        })
    return jsonify(payload)


@students_api_bp.route('/', methods=['POST'])
@api_protected
def create_student():
    if current_user.role not in (Role.MANAGER.value, Role.DIRECTOR.value):
        return jsonify({'error': 'Доступ запрещён'}), 403
    data = request.get_json(silent=True) or {}
    full_name = (data.get('full_name') or '').strip()
    subject_id = data.get('subject_id')
    tutor_id = data.get('tutor_id')
    work_type = data.get('work_type')
    client_price = data.get('client_price')
    if not full_name or not subject_id or not tutor_id or not work_type or client_price in (None, ''):
        return jsonify({'error': 'Заполните имя, предмет, репетитора, вид работы и цену'}), 400
    if work_type not in [item.value for item in WorkType]:
        return jsonify({'error': 'Неизвестный вид работы'}), 400
    try:
        client_price = int(client_price)
        subject_id = int(subject_id)
        tutor_id = int(tutor_id)
    except (TypeError, ValueError):
        return jsonify({'error': 'Некорректные числовые поля'}), 400
    if client_price <= 0:
        return jsonify({'error': 'Цена должна быть больше нуля'}), 400

    tutor = User.query.get(tutor_id)
    if not tutor or tutor.role != Role.TUTOR.value:
        return jsonify({'error': 'Репетитор не найден'}), 400
    if not SubjectCatalog.query.get(subject_id):
        return jsonify({'error': 'Предмет не найден'}), 400

    if current_user.role == Role.MANAGER.value:
        manager_id = current_user.id
    else:
        manager_id = data.get('manager_id')
        manager = User.query.get(manager_id) if manager_id else None
        if not manager or manager.role != Role.MANAGER.value:
            return jsonify({'error': 'Укажите менеджера ученика'}), 400
        manager_id = manager.id

    try:
        student = Student(
            full_name=full_name,
            email=(data.get('email') or '').strip().lower() or None,
            phone=(data.get('phone') or '').strip() or None,
            messenger=data.get('messenger'),
            manager_id=manager_id,
            source=(data.get('source') or 'MANUAL'),
            parent_name=data.get('parent_name'),
            parent_phone=data.get('parent_phone'),
            status=StudentStatus.NEW.value,
            grade=data.get('grade'),
        )
        db.session.add(student)
        db.session.flush()
        BalanceService.create_client_wallet(student.id)
        subject = BalanceService.create_student_subject(
            student_id=student.id,
            subject_id=subject_id,
            tutor_id=tutor_id,
            work_type=work_type,
            client_price=client_price,
        )
        db.session.commit()
    except ValueError as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 400
    except Exception:
        db.session.rollback()
        raise

    return jsonify({
        'id': student.id,
        'full_name': student.full_name,
        'status': student.status,
        'manager_id': student.manager_id,
        'subject_id': subject.id,
        'client_price': subject.client_price,
        'tutor_rate_snapshot': subject.tutor_rate_snapshot,
        'spread': subject.spread,
    }), 201


@students_api_bp.route('/<int:student_id>/subjects', methods=['POST'])
@api_protected
def add_subject(student_id):
    if current_user.role not in (Role.MANAGER.value, Role.DIRECTOR.value):
        return jsonify({'error': 'Доступ запрещён'}), 403
    if not user_can_access_student(current_user, student_id):
        return jsonify({'error': 'Доступ запрещён'}), 403
    data = request.get_json(silent=True) or {}
    subject_id = data.get('subject_id')
    tutor_id = data.get('tutor_id')
    work_type = data.get('work_type')
    client_price = data.get('client_price')
    if not all([subject_id, tutor_id, work_type]) or client_price in (None, ''):
        return jsonify({'error': 'Заполните предмет, репетитора, вид работы и цену'}), 400
    if work_type not in [item.value for item in WorkType]:
        return jsonify({'error': 'Неизвестный вид работы'}), 400
    try:
        subject_id = int(subject_id)
        tutor_id = int(tutor_id)
        client_price = int(client_price)
    except (TypeError, ValueError):
        return jsonify({'error': 'Некорректные числовые поля'}), 400
    if client_price <= 0:
        return jsonify({'error': 'Цена должна быть больше нуля'}), 400
    duplicate = StudentSubject.query.filter_by(
        student_id=student_id,
        subject_id=subject_id,
        tutor_id=tutor_id,
        work_type=work_type,
        is_active=True,
    ).first()
    if duplicate:
        return jsonify({'error': 'Такой предмет уже добавлен', 'id': duplicate.id}), 409
    try:
        row = BalanceService.create_student_subject(
            student_id=student_id,
            subject_id=subject_id,
            tutor_id=tutor_id,
            work_type=work_type,
            client_price=client_price,
        )
        db.session.commit()
    except ValueError as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 400
    return jsonify({
        'id': row.id,
        'student_id': row.student_id,
        'subject_id': row.subject_id,
        'tutor_id': row.tutor_id,
        'work_type': row.work_type,
        'client_price': row.client_price,
        'tutor_rate_snapshot': row.tutor_rate_snapshot,
        'spread': row.spread,
    }), 201
