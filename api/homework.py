from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import Homework, Student, Lesson
from app.models.enums import HomeworkStatus, Role
from app.api.decorators import api_protected
from datetime import datetime

homework_api_bp = Blueprint('homework_api', __name__)


def _get_student_for_current_user():
    """Найти Student-профиль текущего пользователя (по email)."""
    if current_user.role != Role.STUDENT.value:
        return None
    return Student.query.filter_by(email=current_user.email).first()


def _serialize(hw):
    """Сериализация домашки в JSON."""
    return {
        'id': hw.id,
        'lesson_id': hw.lesson_id,
        'tutor_id': hw.tutor_id,
        'tutor_name': hw.tutor.full_name if hw.tutor else None,
        'student_id': hw.student_id,
        'title': hw.title,
        'description': hw.description or '',
        'attachments': hw.attachments or [],
        'status': hw.status,
        'status_label': {
            'ISSUED': 'Выдано',
            'SUBMITTED': 'На проверке',
            'CHECKED': 'Проверено',
            'REVISE': 'На доработку',
        }.get(hw.status, hw.status),
        'student_submission': hw.student_submission or '',
        'student_attachments': hw.student_attachments or [],
        'submitted_at': hw.submitted_at.isoformat() if hw.submitted_at else None,
        'tutor_feedback': hw.tutor_feedback or '',
        'checked_at': hw.checked_at.isoformat() if hw.checked_at else None,
        'deadline': hw.deadline.isoformat() if hw.deadline else None,
        'created_at': hw.created_at.isoformat() if hw.created_at else None,
    }


# ============================================
# СТУДЕНТ
# ============================================

@homework_api_bp.route('/student', methods=['GET'])
@login_required
def get_student_homework():
    """Список домашки для текущего ученика."""
    student = _get_student_for_current_user()
    if not student:
        return jsonify({'homework': []})

    status_filter = request.args.get('status')  # issued / submitted / checked / revise
    query = Homework.query.filter_by(student_id=student.id)

    if status_filter:
        query = query.filter_by(status=status_filter)

    items = query.order_by(Homework.created_at.desc()).all()
    return jsonify({'homework': [_serialize(hw) for hw in items]})


@homework_api_bp.route('/student/<int:hw_id>/submit', methods=['POST'])
@api_protected
def submit_homework(hw_id):
    """Ученик сдаёт домашку."""
    student = _get_student_for_current_user()
    if not student:
        return jsonify({'error': 'Только ученик может сдавать домашку'}), 403

    hw = Homework.query.filter_by(id=hw_id, student_id=student.id).first()
    if not hw:
        return jsonify({'error': 'Домашка не найдена'}), 404

    if hw.status not in (HomeworkStatus.ISSUED.value, HomeworkStatus.REVISE.value):
        return jsonify({'error': f'Нельзя сдать в статусе {hw.status}'}), 400

    data = request.get_json() or {}
    hw.student_submission = data.get('submission', '').strip()
    hw.student_attachments = data.get('attachments', [])
    hw.submitted_at = datetime.utcnow()
    hw.status = HomeworkStatus.SUBMITTED.value
    db.session.commit()

    return jsonify({'success': True, 'message': 'Домашка отправлена на проверку'})


# ============================================
# РЕПЕТИТОР
# ============================================

@homework_api_bp.route('/', methods=['POST'])
@api_protected
def create_homework():
    """Репетитор создаёт домашку."""
    if current_user.role not in (Role.TUTOR.value, Role.DIRECTOR.value, Role.MANAGER.value):
        return jsonify({'error': 'Доступ запрещён'}), 403

    data = request.get_json() or {}
    lesson_id = data.get('lesson_id')
    title = (data.get('title') or '').strip()
    description = data.get('description', '')
    deadline_raw = data.get('deadline')

    if not lesson_id or not title:
        return jsonify({'error': 'Укажите lesson_id и title'}), 400

    lesson = Lesson.query.get(lesson_id)
    if not lesson:
        return jsonify({'error': 'Занятие не найдено'}), 404

    if current_user.role == Role.TUTOR.value and lesson.tutor_id != current_user.id:
        return jsonify({'error': 'Это не ваше занятие'}), 403

    if not lesson.student_id:
        return jsonify({'error': 'У занятия нет ученика'}), 400

    deadline = None
    if deadline_raw:
        try:
            deadline = datetime.fromisoformat(deadline_raw.replace('Z', '+00:00'))
        except ValueError:
            return jsonify({'error': 'Неверный формат deadline'}), 400

    hw = Homework(
        lesson_id=lesson.id,
        tutor_id=lesson.tutor_id,
        student_id=lesson.student_id,
        title=title,
        description=description,
        deadline=deadline,
        status=HomeworkStatus.ISSUED.value,
        attachments=data.get('attachments', []),
    )
    db.session.add(hw)
    db.session.commit()

    return jsonify({'success': True, 'id': hw.id, 'homework': _serialize(hw)}), 201


@homework_api_bp.route('/tutor', methods=['GET'])
@login_required
def get_tutor_homework():
    """Список домашки, выданной текущим репетитором."""
    if current_user.role != Role.TUTOR.value:
        return jsonify({'error': 'Доступ запрещён'}), 403

    items = Homework.query.filter_by(tutor_id=current_user.id) \
        .order_by(Homework.created_at.desc()).all()

    return jsonify({'homework': [_serialize(hw) for hw in items]})


@homework_api_bp.route('/<int:hw_id>/check', methods=['POST'])
@api_protected
def check_homework(hw_id):
    """Репетитор проверяет домашку и оставляет feedback."""
    hw = Homework.query.get_or_404(hw_id)

    if current_user.role == Role.TUTOR.value and hw.tutor_id != current_user.id:
        return jsonify({'error': 'Это не ваша домашка'}), 403

    data = request.get_json() or {}
    feedback = (data.get('feedback') or '').strip()
    verdict = data.get('verdict', 'checked')

    if not feedback:
        return jsonify({'error': 'Укажите feedback'}), 400

    if verdict not in ('checked', 'revise'):
        return jsonify({'error': 'verdict должен быть checked или revise'}), 400

    hw.tutor_feedback = feedback
    hw.checked_at = datetime.utcnow()
    hw.status = HomeworkStatus.CHECKED.value if verdict == 'checked' else HomeworkStatus.REVISE.value
    db.session.commit()

    return jsonify({'success': True, 'message': 'Проверено', 'homework': _serialize(hw)})