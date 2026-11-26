from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app import db
from app.api.decorators import api_protected
from app.models import User, Lesson, StudentSubject, TutorSubject, SubjectCatalog
from datetime import datetime

tutors_api_bp = Blueprint('tutors_api', __name__)

@tutors_api_bp.route('/me', methods=['GET'])
@login_required
def get_tutor_stats():
    """Статистика репетитора: часы и рубли"""
    if current_user.role != 'TUTOR':
        return jsonify({'error': 'Доступ запрещён'}), 403

    # Часы за текущий месяц
    now = datetime.utcnow()
    month_start = datetime(now.year, now.month, 1)
    
    lessons = Lesson.query.filter(
        Lesson.tutor_id == current_user.id,
        Lesson.scheduled_at >= month_start
    ).all()
    
    total_hours = sum(l.duration_hours for l in lessons)
    
    # Рубли = часы × ставка-снимок
    total_rub = 0
    for l in lessons:
        ss = StudentSubject.query.get(l.student_subject_id)
        if ss:
            total_rub += l.duration_hours * ss.tutor_rate_snapshot
    
    return jsonify({
        'hours': float(total_hours),
        'rubles': int(total_rub),
        'rate': current_user.hourly_rate or 0
    })

@tutors_api_bp.route('/me/convert', methods=['POST'])
@login_required
def convert_currency():
    """Конвертация часов ↔ рубли (для UI)"""
    if current_user.role != 'TUTOR':
        return jsonify({'error': 'Доступ запрещён'}), 403
    
    data = request.get_json()
    mode = data.get('mode')  # hours_to_rub, rub_to_hours
    value = data.get('value', 0)
    
    rate = current_user.hourly_rate or 0
    
    if mode == 'hours_to_rub':
        result = value * rate
    elif mode == 'rub_to_hours':
        result = value / rate if rate > 0 else 0
    else:
        return jsonify({'error': 'Неверный режим'}), 400
    
    return jsonify({'result': result})

@tutors_api_bp.route('/<int:tutor_id>', methods=['PUT'])
@api_protected
def update_tutor(tutor_id):
    """Обновить данные репетитора"""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        return jsonify({'error': 'Доступ запрещён'}), 403
    
    tutor = User.query.get_or_404(tutor_id)
    
    # Проверка доступа
    if current_user.role == 'MANAGER' and tutor.manager_id != current_user.id:
        return jsonify({'error': 'Этот репетитор не принадлежит вам'}), 403
    
    data = request.get_json()
    
    if 'full_name' in data:
        tutor.full_name = data['full_name']
    
    if 'display_name' in data:
        tutor.display_name = data['display_name']
    
    if 'phone' in data:
        tutor.phone = data['phone']
    
    if 'subject' in data:
        tutor.subject = data['subject']
    
    if 'hourly_rate' in data:
        tutor.hourly_rate = int(data['hourly_rate'])
    
    if 'timezone' in data:
        tutor.timezone = data['timezone']
    
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Данные обновлены'})

@tutors_api_bp.route('/<int:tutor_id>/subjects', methods=['GET'])
@login_required
def get_tutor_subjects(tutor_id):
    """Список предметов репетитора."""
    if current_user.role not in ['MANAGER', 'DIRECTOR', 'TUTOR']:
        return jsonify({'error': 'Доступ запрещён'}), 403

    tutor = User.query.get_or_404(tutor_id)

    # Репетитор видит только себя
    if current_user.role == 'TUTOR' and tutor.id != current_user.id:
        return jsonify({'error': 'Доступ запрещён'}), 403

    items = TutorSubject.query.filter_by(tutor_id=tutor_id, is_active=True).all()

    return jsonify({
        'subjects': [{
            'id': ts.id,
            'subject_id': ts.subject_id,
            'subject_name': ts.subject.full_name if ts.subject else None,
            'color_hex': ts.subject.color_hex if ts.subject else None,
            'is_primary': ts.is_primary,
            'hourly_rate': ts.hourly_rate,
        } for ts in items]
    })


@tutors_api_bp.route('/<int:tutor_id>/subjects', methods=['POST'])
@api_protected
def add_tutor_subject(tutor_id):
    """Добавить предмет репетитору."""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        return jsonify({'error': 'Доступ запрещён'}), 403

    tutor = User.query.get_or_404(tutor_id)

    if current_user.role == 'MANAGER' and tutor.manager_id != current_user.id:
        return jsonify({'error': 'Этот репетитор не принадлежит вам'}), 403

    data = request.get_json() or {}
    subject_id = data.get('subject_id')
    hourly_rate = data.get('hourly_rate')
    is_primary = bool(data.get('is_primary', False))

    if not subject_id:
        return jsonify({'error': 'Укажите предмет'}), 400

    subject = SubjectCatalog.query.get(subject_id)
    if not subject or not subject.is_active:
        return jsonify({'error': 'Предмет не найден или неактивен'}), 404

    existing = TutorSubject.query.filter_by(
        tutor_id=tutor.id, subject_id=subject_id
    ).first()
    if existing:
        return jsonify({'error': 'Этот предмет уже добавлен репетитору'}), 400

    # Если is_primary=True — снимаем флаг с остальных
    if is_primary:
        TutorSubject.query.filter_by(tutor_id=tutor.id, is_primary=True).update(
            {'is_primary': False}
        )

    # Если это первый предмет — делаем основным автоматически
    count = TutorSubject.query.filter_by(tutor_id=tutor.id, is_active=True).count()
    if count == 0:
        is_primary = True

    ts = TutorSubject(
        tutor_id=tutor.id,
        subject_id=subject_id,
        is_primary=is_primary,
        hourly_rate=int(hourly_rate) if hourly_rate else None,
    )
    db.session.add(ts)

    # Синхронизируем старое поле User.subject
    tutor.subject = tutor.primary_subject_name

    db.session.commit()

    return jsonify({
        'success': True,
        'message': f'Предмет «{subject.full_name}» добавлен',
        'subject': {
            'id': ts.id,
            'subject_id': ts.subject_id,
            'subject_name': subject.full_name,
            'color_hex': subject.color_hex,
            'is_primary': ts.is_primary,
            'hourly_rate': ts.hourly_rate,
        }
    })


@tutors_api_bp.route('/<int:tutor_id>/subjects/<int:ts_id>', methods=['DELETE'])
@api_protected
def remove_tutor_subject(tutor_id, ts_id):
    """Удалить предмет у репетитора."""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        return jsonify({'error': 'Доступ запрещён'}), 403

    tutor = User.query.get_or_404(tutor_id)
    ts = TutorSubject.query.get_or_404(ts_id)

    if ts.tutor_id != tutor.id:
        return jsonify({'error': 'Предмет не принадлежит этому репетитору'}), 403

    if current_user.role == 'MANAGER' and tutor.manager_id != current_user.id:
        return jsonify({'error': 'Доступ запрещён'}), 403

    was_primary = ts.is_primary
    db.session.delete(ts)
    db.session.flush()

    # Если удалили основной — назначаем новый
    if was_primary:
        new_primary = TutorSubject.query.filter_by(
            tutor_id=tutor.id, is_active=True
        ).first()
        if new_primary:
            new_primary.is_primary = True

    tutor.subject = tutor.primary_subject_name
    db.session.commit()

    return jsonify({'success': True, 'message': 'Предмет удалён'})


@tutors_api_bp.route('/<int:tutor_id>/subjects/<int:ts_id>', methods=['PUT'])
@api_protected
def update_tutor_subject(tutor_id, ts_id):
    """Обновить предмет репетитора (ставка / основной)."""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        return jsonify({'error': 'Доступ запрещён'}), 403

    tutor = User.query.get_or_404(tutor_id)
    ts = TutorSubject.query.get_or_404(ts_id)

    if ts.tutor_id != tutor.id:
        return jsonify({'error': 'Предмет не принадлежит этому репетитору'}), 403

    if current_user.role == 'MANAGER' and tutor.manager_id != current_user.id:
        return jsonify({'error': 'Доступ запрещён'}), 403

    data = request.get_json() or {}

    if 'hourly_rate' in data:
        ts.hourly_rate = int(data['hourly_rate']) if data['hourly_rate'] else None

    if data.get('is_primary') is True:
        TutorSubject.query.filter_by(tutor_id=tutor.id, is_primary=True).update(
            {'is_primary': False}
        )
        ts.is_primary = True

    db.session.commit()
    tutor.subject = tutor.primary_subject_name

    return jsonify({'success': True, 'message': 'Обновлено'})