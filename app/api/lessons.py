from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import Lesson, StudentSubject
from app.models.enums import LessonOutcome, Role
from app.api.decorators import api_protected
from app.services.lesson_service import LessonService
from datetime import datetime, timedelta
from app.utils.datetime_utils import DateTimeUtils

lessons_api_bp = Blueprint('lessons_api', __name__)


@lessons_api_bp.route('/', methods=['GET'])
@login_required
def get_lessons():
    """Получить занятия за период с фильтрами."""
    start = request.args.get('start')
    end = request.args.get('end')
    filter_type = request.args.get('filter', 'all')
    tutor_id = request.args.get('tutor_id')
    
    if not start or not end:
        return jsonify({'error': 'Укажите start и end'}), 400
    
    try:
        start_dt = datetime.fromisoformat(start.replace('Z', '+00:00'))
        end_dt = datetime.fromisoformat(end.replace('Z', '+00:00'))
    except ValueError:
        return jsonify({'error': 'Неверный формат даты'}), 400
    
    # Используем сервис
    lessons = LessonService.get_lessons(
        start_dt=start_dt,
        end_dt=end_dt,
        user=current_user,
        filter_type=filter_type,
        tutor_id=int(tutor_id) if tutor_id else None
    )
    
    return jsonify({
        'lessons': [LessonService.format_lesson(l) for l in lessons]
    })


@lessons_api_bp.route('/', methods=['POST'])
@api_protected
def create_lesson():
    """Создать занятие."""
    data = request.get_json()
    
    student_subject_id = data.get('student_subject_id')
    scheduled_at = data.get('scheduled_at')
    duration_hours = data.get('duration_hours', 1.0)
    is_trial = data.get('is_trial', False)
    
    if not student_subject_id or not scheduled_at:
        return jsonify({'error': 'Укажите предмет и время'}), 400
    
    try:
        scheduled_dt = DateTimeUtils.parse_wall(scheduled_at)
    except ValueError:
        return jsonify({'error': 'Неверный формат времени'}), 400
    
    try:
        lesson = LessonService.create_lesson(
            student_subject_id=int(student_subject_id),
            scheduled_at=scheduled_dt,
            user=current_user,
            duration_hours=float(duration_hours),
            is_trial=bool(is_trial)
        )
        
        return jsonify({
            'id': lesson.id,
            'message': 'Занятие создано',
            'lesson': LessonService.format_lesson(lesson)
        }), 201
        
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except PermissionError as e:
        return jsonify({'error': str(e)}), 403


@lessons_api_bp.route('/<int:lesson_id>/move', methods=['POST'])
@api_protected
def move_lesson(lesson_id):
    """Перенести занятие."""
    data = request.get_json()
    new_time = data.get('new_time')
    reason = data.get('reason')
    
    if not new_time:
        return jsonify({'error': 'Укажите новое время'}), 400
    
    try:
        new_dt = DateTimeUtils.parse_wall(new_time)
    except ValueError:
        return jsonify({'error': 'Неверный формат времени'}), 400
    
    try:
        lesson = LessonService.move_lesson(
            lesson_id=lesson_id,
            user=current_user,
            new_time=new_dt,
            reason=reason
        )
        return jsonify({'success': True, 'message': 'Занятие перенесено'})
        
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except PermissionError as e:
        return jsonify({'error': str(e)}), 403


@lessons_api_bp.route('/<int:lesson_id>/cancel', methods=['POST'])
@api_protected
def cancel_lesson(lesson_id):
    """Отменить занятие."""
    data = request.get_json()
    reason = data.get('reason')
    
    try:
        lesson = LessonService.cancel_lesson(
            lesson_id=lesson_id,
            user=current_user,
            reason=reason
        )
        return jsonify({'success': True, 'message': 'Занятие отменено'})
        
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except PermissionError as e:
        return jsonify({'error': str(e)}), 403


@lessons_api_bp.route('/<int:lesson_id>/close', methods=['POST'])
@api_protected
def close_lesson(lesson_id):
    """Закрыть занятие."""
    data = request.get_json()
    outcome = data.get('outcome')
    comment = data.get('comment', '')
    
    try:
        lesson = LessonService.close_lesson(
            lesson_id=lesson_id,
            user=current_user,
            outcome=outcome,
            comment=comment
        )
        db.session.commit()
        return jsonify({
            'success': True,
            'message': 'Занятие закрыто',
            'lesson_id': lesson.id,
            'outcome': lesson.outcome,
        })
        
    except ValueError as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 400
    except PermissionError as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 403


@lessons_api_bp.route('/<int:lesson_id>/rollback', methods=['POST'])
@api_protected
def rollback_lesson(lesson_id):
    """Откатить закрытие занятия."""
    data = request.get_json()
    reason = data.get('reason')
    
    try:
        lesson = LessonService.rollback_lesson(
            lesson_id=lesson_id,
            user=current_user,
            reason=reason
        )
        return jsonify({'success': True, 'message': 'Откат выполнен'})
        
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except PermissionError as e:
        return jsonify({'error': str(e)}), 403