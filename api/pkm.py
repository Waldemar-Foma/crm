from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import Lesson
from app.api.decorators import api_protected
from app.services.pkm_service import PkmService
from app.services.pkm_renderer import PkmRenderer
from app.services.lesson_service import LessonService

pkm_api_bp = Blueprint('pkm_api', __name__)


@pkm_api_bp.route('/test', methods=['GET'])
def test():
    return jsonify({'status': 'ok', 'message': 'ПКМ API работает'})


@pkm_api_bp.route('/<action>', methods=['POST'])
@api_protected
def handle_action(action):
    data = request.get_json() or {}

    if action == 'edit_lesson':
        return _handle_edit_lesson(data)
    if action == 'move_lesson':
        return _handle_move_lesson(data)
    if action == 'cancel_lesson':
        return _handle_cancel_lesson(data)
    if action == 'close_lesson':
        return _handle_close_lesson(data)
    if action == 'add_lesson':
        return _handle_add_lesson(data)

    if action == 'fix_lead':
        return _handle_fix_lead(data)
    if action == 'convert_lead':
        return _handle_convert_lead(data)

    if action == 'metric_details':
        return _handle_metric_details(data)
    if action == 'copy_metric':
        return _handle_copy_metric(data)
    if action == 'export_metric':
        return _handle_export_metric(data)
    if action == 'copy_text':
        return _handle_copy_text(data)

    return jsonify({'error': 'Неизвестное действие'}), 400


def _handle_edit_lesson(data):
    lesson_id = data.get('lesson_id')
    if not lesson_id:
        return jsonify({'error': 'ID занятия не указан'}), 400

    lesson = Lesson.query.get(lesson_id)
    if not lesson:
        return jsonify({'error': 'Занятие не найдено'}), 404

    if current_user.role == 'TUTOR' and lesson.tutor_id != current_user.id:
        return jsonify({'error': 'Доступ запрещён'}), 403

    return jsonify(PkmRenderer.render_edit_lesson(lesson))


def _handle_move_lesson(data):
    lesson_id = data.get('lesson_id')
    if not lesson_id:
        return jsonify({'error': 'ID занятия не указан'}), 400

    lesson = Lesson.query.get(lesson_id)
    if not lesson:
        return jsonify({'error': 'Занятие не найдено'}), 404

    if current_user.role == 'TUTOR' and lesson.tutor_id != current_user.id:
        return jsonify({'error': 'Доступ запрещён'}), 403

    if lesson.outcome:
        return jsonify({'error': 'Занятие уже закрыто'}), 400

    return jsonify(PkmRenderer.render_move_lesson(lesson))


def _handle_cancel_lesson(data):
    lesson_id = data.get('lesson_id')
    if not lesson_id:
        return jsonify({'error': 'ID занятия не указан'}), 400

    lesson = Lesson.query.get(lesson_id)
    if not lesson:
        return jsonify({'error': 'Занятие не найдено'}), 404

    if current_user.role == 'TUTOR' and lesson.tutor_id != current_user.id:
        return jsonify({'error': 'Доступ запрещён'}), 403

    if lesson.outcome:
        return jsonify({'error': 'Занятие уже закрыто'}), 400

    return jsonify(PkmRenderer.render_cancel_lesson(lesson))


def _handle_close_lesson(data):
    lesson_id = data.get('lesson_id')
    if not lesson_id:
        return jsonify({'error': 'ID занятия не указан'}), 400

    lesson = Lesson.query.get(lesson_id)
    if not lesson:
        return jsonify({'error': 'Занятие не найдено'}), 404

    if current_user.role == 'TUTOR' and lesson.tutor_id != current_user.id:
        return jsonify({'error': 'Доступ запрещён'}), 403

    if lesson.outcome:
        return jsonify({'error': 'Занятие уже закрыто'}), 400

    return jsonify(PkmRenderer.render_close_lesson(lesson))


def _handle_add_lesson(data):
    student_id = data.get('student_id')
    date = data.get('date')

    return jsonify(PkmRenderer.render_add_lesson(
        user=current_user,
        student_id=student_id,
        date=date
    ))


def _handle_fix_lead(data):
    try:
        result = PkmService.fix_lead(
            lead_id=data.get('lead_id'),
            user=current_user
        )
        return jsonify(result)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except PermissionError as e:
        return jsonify({'error': str(e)}), 403


def _handle_convert_lead(data):
    try:
        result = PkmService.convert_lead(
            lead_id=data.get('lead_id'),
            user=current_user
        )
        return jsonify(result)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except PermissionError as e:
        return jsonify({'error': str(e)}), 403


def _handle_metric_details(data):
    try:
        result = PkmService.get_metric_details(
            metric=data.get('metric', 'Неизвестная метрика'),
            value=data.get('value', '—')
        )
        return jsonify(PkmRenderer.render_metric_details(
            metric=data.get('metric', 'Неизвестная метрика'),
            value=data.get('value', '—')
        ))
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


def _handle_copy_metric(data):
    try:
        result = PkmService.copy_metric(
            name=data.get('name', 'Метрика'),
            value=data.get('value', '')
        )
        return jsonify(result)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


def _handle_export_metric(data):
    try:
        result = PkmService.export_metric(
            metric=data.get('metric'),
            value=data.get('value'),
            name=data.get('name'),
            user=current_user,
            referrer=request.referrer
        )
        return jsonify(result)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


def _handle_copy_text(data):
    try:
        result = PkmService.copy_text(
            text=data.get('text', '')
        )
        return jsonify(result)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400