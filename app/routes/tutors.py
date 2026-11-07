# app/routes/tutors.py
from flask import Blueprint, render_template, request, flash, redirect, url_for, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import User, SubjectCatalog, RateCard, ChangeRequest, StudentSubject
from app.services.rate_service import RateService
from app.models.enums import WorkType
from datetime import datetime

tutors_bp = Blueprint('tutors', __name__)

@tutors_bp.route('/')
@login_required
def list_tutors():
    """Список репетиторов"""
    if current_user.role not in ['DIRECTOR', 'MANAGER']:
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('dashboard.index'))
    
    # Фильтрация по роли
    if current_user.role == 'MANAGER':
        tutors = User.query.filter_by(role='TUTOR', is_active=True, manager_id=current_user.id).all()
    else:
        tutors = User.query.filter_by(role='TUTOR', is_active=True).all()
    
    # Добавляем часы за месяц
    from app.models import Lesson
    from app.models.enums import LessonOutcome
    
    month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    
    for tutor in tutors:
        hours = db.session.query(db.func.sum(Lesson.duration_hours)).filter(
            Lesson.tutor_id == tutor.id,
            Lesson.scheduled_at >= month_start,
            Lesson.outcome == LessonOutcome.CONDUCTED.value
        ).scalar() or 0
        
        tutor.hours = float(hours)
    
    return render_template('tutors/list.html', title='Репетиторы', tutors=tutors)


@tutors_bp.route('/payouts')
@login_required
def payouts():
    """Окно «Выплаты»: выдача заданий и выплата через Консоль.Про."""
    if current_user.role != 'DIRECTOR':
        flash('Выплаты запускает только руководитель', 'danger')
        return redirect(url_for('dashboard.index'))
    from app.services.console_service import ConsoleService
    payout = ConsoleService.payout_readiness()
    return render_template('tutors/payouts.html', title='Выплаты', payout=payout)

@tutors_bp.route('/<int:tutor_id>')
@login_required
def tutor_detail(tutor_id):
    """Карточка репетитора"""
    if current_user.role not in ['DIRECTOR', 'MANAGER', 'HR']:
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('dashboard.index'))
    
    tutor = User.query.get_or_404(tutor_id)
    
    # Проверка доступа
    if current_user.role == 'MANAGER' and tutor.manager_id != current_user.id:
        flash('Этот репетитор не принадлежит вам', 'danger')
        return redirect(url_for('tutors.list_tutors'))
    
    # Получаем карту ставок
    rate_cards = RateService.get_cards_for_tutor(tutor.id)
    
    # Получаем учеников репетитора
    students = StudentSubject.query.filter_by(tutor_id=tutor.id).all()
    
    return render_template('tutors/detail.html', 
                         tutor=tutor,
                         rate_cards=rate_cards,
                         students=students)

@tutors_bp.route('/<int:tutor_id>/rates', methods=['GET', 'POST'])
@login_required
def tutor_rates(tutor_id):
    """Страница ставок репетитора"""
    if current_user.role not in ['DIRECTOR', 'MANAGER']:
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('dashboard.index'))
    
    tutor = User.query.get_or_404(tutor_id)
    
    # Проверка доступа
    if current_user.role == 'MANAGER' and tutor.manager_id != current_user.id:
        flash('Этот репетитор не принадлежит вам', 'danger')
        return redirect(url_for('tutors.list_tutors'))
    
    if request.method == 'POST':
        work_type = request.form.get('work_type')
        subject_id = request.form.get('subject_id')
        rate = request.form.get('rate')
        position = request.form.get('position', type=int)
        
        if not work_type or not rate:
            flash('Заполните все поля', 'danger')
            return redirect(url_for('tutors.tutor_rates', tutor_id=tutor.id))
        
        # Преобразуем work_type
        if work_type == 'ANY':
            work_type_value = 'ANY'
        else:
            work_type_value = work_type
        
        # Преобразуем subject_id
        if subject_id == 'ANY' or not subject_id:
            subject_id_value = None
        else:
            subject_id_value = int(subject_id)
        
        try:
            RateService.create_rate_card(
                tutor_id=tutor.id,
                work_type=work_type_value,
                subject_id=subject_id_value,
                rate=int(rate),
                position=position
            )
            flash('Ставка добавлена', 'success')
        except Exception as e:
            flash(f'Ошибка: {str(e)}', 'danger')
        
        return redirect(url_for('tutors.tutor_rates', tutor_id=tutor.id))
    
    rate_cards = RateService.get_cards_for_tutor(tutor.id)
    subjects = SubjectCatalog.query.filter_by(is_active=True).all()
    
    return render_template('tutors/rates.html', 
                         tutor=tutor,
                         rate_cards=rate_cards,
                         subjects=subjects)

@tutors_bp.route('/rates/<int:rate_card_id>/edit', methods=['POST'])
@login_required
def edit_rate_card(rate_card_id):
    """Редактирование строки карты ставок"""
    if current_user.role not in ['DIRECTOR', 'MANAGER']:
        return jsonify({'error': 'Доступ запрещён'}), 403
    
    rate_card = RateCard.query.get_or_404(rate_card_id)
    
    # Проверка доступа
    if current_user.role == 'MANAGER' and rate_card.tutor.manager_id != current_user.id:
        return jsonify({'error': 'Доступ запрещён'}), 403
    
    data = request.get_json()
    
    if 'rate' in data:
        old_rate = rate_card.rate
        rate_card.rate = int(data['rate'])
        
        # Запись в аудит
        audit = ChangeRequest(
            user_id=current_user.id,
            field_name='tutor_rate',
            field_name_ru='Ставка репетитора',
            current_value=str(old_rate),
            requested_value=str(rate_card.rate),
            reason=f'Изменение ставки для {rate_card.tutor.full_name}',
            status='approved'
        )
        db.session.add(audit)
    
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Ставка обновлена'})

@tutors_bp.route('/rates/<int:rate_card_id>/delete', methods=['POST'])
@login_required
def delete_rate_card(rate_card_id):
    """Удаление строки из карты ставок"""
    if current_user.role not in ['DIRECTOR', 'MANAGER']:
        return jsonify({'error': 'Доступ запрещён'}), 403
    
    rate_card = RateCard.query.get_or_404(rate_card_id)
    
    # Проверка доступа
    if current_user.role == 'MANAGER' and rate_card.tutor.manager_id != current_user.id:
        return jsonify({'error': 'Доступ запрещён'}), 403
    
    # Запись в аудит
    audit = ChangeRequest(
        user_id=current_user.id,
        field_name='tutor_rate',
        field_name_ru='Ставка репетитора',
        current_value=str(rate_card.rate),
        requested_value='0',
        reason=f'Удаление ставки для {rate_card.tutor.full_name}',
        status='approved'
    )
    db.session.add(audit)
    
    rate_card.is_active = False
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Ставка удалена'})

@tutors_bp.route('/<int:tutor_id>/rates/apply-all', methods=['POST'])
@login_required
def apply_rates_to_all(tutor_id):
    """Применить ставки ко всем ученикам репетитора"""
    if current_user.role not in ['DIRECTOR', 'MANAGER']:
        return jsonify({'error': 'Доступ запрещён'}), 403
    
    tutor = User.query.get_or_404(tutor_id)
    
    if current_user.role == 'MANAGER' and tutor.manager_id != current_user.id:
        return jsonify({'error': 'Доступ запрещён'}), 403
    
    # Получаем всех учеников репетитора
    student_subjects = StudentSubject.query.filter_by(tutor_id=tutor.id).all()
    
    updated = 0
    for ss in student_subjects:
        # Получаем новую ставку
        new_rate = RateService.get_rate(tutor.id, ss.work_type, ss.subject_id)
        
        if new_rate > 0 and new_rate != ss.tutor_rate_snapshot:
            old_rate = ss.tutor_rate_snapshot
            ss.tutor_rate_snapshot = new_rate
            ss.spread = ss.client_price - new_rate
            
            # Запись в аудит
            audit = ChangeRequest(
                user_id=current_user.id,
                field_name='student_tutor_rate',
                field_name_ru='Ставка в предмете ученика',
                current_value=str(old_rate),
                requested_value=str(new_rate),
                reason=f'Массовое обновление ставок для {tutor.full_name}',
                status='approved'
            )
            db.session.add(audit)
            
            updated += 1
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': f'Обновлено {updated} предметов учеников',
        'updated': updated
    })