from decimal import Decimal, InvalidOperation

from flask import Blueprint, request, jsonify
from flask_login import current_user
from app import db
from app.models import Lesson
from app.api.decorators import api_protected
from app.services.pkm_service import PkmService
from app.services.pkm_renderer import PkmRenderer
from app.services.lesson_service import LessonService
from app.utils.datetime_utils import DateTimeUtils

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


def _is_submit(data):
    return bool(data.get('_submit'))


def _lesson_for_form(data):
    raw = data.get('lesson_id')
    if raw in (None, ''):
        return None, (jsonify({'error': 'ID занятия не указан'}), 400)
    try:
        lesson_id = int(raw)
    except (TypeError, ValueError):
        return None, (jsonify({'error': 'ID занятия не указан'}), 400)
    lesson = Lesson.query.get(lesson_id)
    if not lesson:
        return None, (jsonify({'error': 'Занятие не найдено'}), 404)
    try:
        LessonService.assert_can_change(current_user, lesson)
    except PermissionError as exc:
        return None, (jsonify({'error': str(exc)}), 403)
    return lesson, None


def _parse_when(value):
    if value is None or str(value).strip() == '':
        raise ValueError('Укажите дату и время')
    try:
        parsed = DateTimeUtils.parse_wall(str(value).strip())
    except ValueError:
        raise ValueError('Неверный формат даты и времени')
    if parsed is None:
        raise ValueError('Неверный формат даты и времени')
    return parsed


def _parse_hours(value):
    if value in (None, ''):
        raise ValueError('Укажите длительность')
    try:
        hours = Decimal(str(value).replace(',', '.'))
    except (InvalidOperation, ValueError):
        raise ValueError('Некорректная длительность')
    if hours < Decimal('0.5') or hours > Decimal('8'):
        raise ValueError('Длительность должна быть от 0.5 до 8 часов')
    return float(hours)


def _reason(value, label):
    text = (value or '').strip()
    if len(text) < 10:
        raise ValueError(f'{label}: минимум 10 символов')
    return text[:500]


def _as_bool(value):
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ('1', 'true', 'on', 'yes')


def _saved(lesson, message):
    db.session.commit()
    return jsonify({
        'success': True,
        'message': message,
        'lesson_id': lesson.id,
        'scheduled_at': DateTimeUtils.utc_iso(lesson.scheduled_at),
        'outcome': lesson.outcome,
        'refresh': 'calendar',
    })


def _failed(exc, code):
    db.session.rollback()
    return jsonify({'success': False, 'error': str(exc)}), code


def _handle_edit_lesson(data):
    lesson, error = _lesson_for_form(data)
    if error:
        return error
    if not _is_submit(data):
        return jsonify(PkmRenderer.render_edit_lesson(lesson))
    try:
        updated = LessonService.update_lesson(
            lesson_id=lesson.id,
            user=current_user,
            scheduled_at=_parse_when(data.get('scheduled_at')),
            duration_hours=_parse_hours(data.get('duration_hours')),
            is_trial=_as_bool(data.get('is_trial')),
        )
        return _saved(updated, 'Занятие сохранено')
    except ValueError as exc:
        return _failed(exc, 400)
    except PermissionError as exc:
        return _failed(exc, 403)


def _handle_move_lesson(data):
    lesson, error = _lesson_for_form(data)
    if error:
        return error
    if lesson.outcome:
        return jsonify({'success': False, 'error': 'Занятие уже закрыто'}), 400
    if not _is_submit(data):
        return jsonify(PkmRenderer.render_move_lesson(lesson))
    try:
        moved = LessonService.move_lesson(
            lesson_id=lesson.id,
            user=current_user,
            new_time=_parse_when(data.get('new_time')),
            reason=_reason(data.get('reason'), 'Причина переноса'),
        )
        return _saved(moved, 'Занятие перенесено')
    except ValueError as exc:
        return _failed(exc, 400)
    except PermissionError as exc:
        return _failed(exc, 403)


def _handle_cancel_lesson(data):
    lesson, error = _lesson_for_form(data)
    if error:
        return error
    if lesson.outcome:
        return jsonify({'success': False, 'error': 'Занятие уже закрыто'}), 400
    if not _is_submit(data):
        return jsonify(PkmRenderer.render_cancel_lesson(lesson))
    try:
        cancelled = LessonService.cancel_lesson(
            lesson_id=lesson.id,
            user=current_user,
            reason=_reason(data.get('reason'), 'Причина отмены'),
        )
        return _saved(cancelled, 'Занятие отменено')
    except ValueError as exc:
        return _failed(exc, 400)
    except PermissionError as exc:
        return _failed(exc, 403)


def _handle_close_lesson(data):
    lesson, error = _lesson_for_form(data)
    if error:
        return error
    if lesson.outcome:
        return jsonify({'success': False, 'error': 'Занятие уже закрыто'}), 400
    if not _is_submit(data):
        return jsonify(PkmRenderer.render_close_lesson(lesson))
    outcome = (data.get('outcome') or '').strip()
    comment = (data.get('comment') or '').strip()
    if outcome in ('CUSTOM', 'CANCELLED') and len(comment) < 10:
        return jsonify({
            'success': False,
            'error': 'Для этого исхода нужен комментарий не короче 10 символов',
        }), 400
    try:
        closed = LessonService.close_lesson(
            lesson_id=lesson.id,
            user=current_user,
            outcome=outcome,
            comment=comment[:500],
        )
        return _saved(closed, 'Занятие закрыто')
    except ValueError as exc:
        return _failed(exc, 400)
    except PermissionError as exc:
        return _failed(exc, 403)


def _handle_add_lesson(data):
    if not _is_submit(data):
        return jsonify(PkmRenderer.render_add_lesson(
            user=current_user,
            student_id=data.get('student_id'),
            date=data.get('date'),
            time=data.get('time'),
        ))
    when = data.get('scheduled_at')
    if not when and data.get('date') and data.get('time'):
        when = f"{data.get('date')} {data.get('time')}"
    try:
        subject_id = int(data.get('student_subject_id'))
    except (TypeError, ValueError):
        return jsonify({'success': False, 'error': 'Выберите ученика и предмет'}), 400
    try:
        lesson = LessonService.create_lesson(
            student_subject_id=subject_id,
            scheduled_at=_parse_when(when),
            user=current_user,
            duration_hours=_parse_hours(data.get('duration_hours')),
            is_trial=False,
        )
        if _as_bool(data.get('is_trial')):
            lesson.is_trial = True
        return _saved(lesson, 'Занятие создано')
    except ValueError as exc:
        return _failed(exc, 400)
    except PermissionError as exc:
        return _failed(exc, 403)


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