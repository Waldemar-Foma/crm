from flask import Blueprint, render_template, request, flash, redirect, url_for, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import Student, User, SubjectCatalog, StudentSubject, Lesson
from app.services.rate_service import RateService
from app.models.enums import StudentStatus
from decimal import Decimal
from datetime import datetime

students_bp = Blueprint('students', __name__)

@students_bp.route('/')
@login_required
def list_students():
    """Список учеников"""
    if current_user.role not in ['MANAGER', 'DIRECTOR', 'TUTOR']:
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('dashboard.index'))
    
    # Фильтрация по роли
    if current_user.role == 'DIRECTOR':
        students = Student.query.all()
    elif current_user.role == 'MANAGER':
        students = Student.query.filter_by(manager_id=current_user.id).all()
    elif current_user.role == 'TUTOR':
        students = Student.query.join(StudentSubject).filter(
            StudentSubject.tutor_id == current_user.id
        ).distinct().all()
    else:
        students = []
    
    from app.services.dds_schema import ensure_dds_schema
    ensure_dds_schema()
    now = datetime.utcnow()
    for student in students:
        last_at = db.session.query(db.func.max(Lesson.scheduled_at)).filter(
            Lesson.student_id == student.id,
            Lesson.is_rolled_back == False,
            Lesson.outcome.isnot(None),
        ).scalar()
        student.idle_days = (now - last_at).days if last_at else None
        names = []
        labels = []
        for subject in student.subjects:
            subject.spread_category = get_spread_category(subject.spread)
            prepaid = float(subject.hour_balance.prepaid_hours or 0) if subject.hour_balance else 0
            debt = db.session.query(db.func.coalesce(db.func.sum(Lesson.duration_hours), 0)).filter(
                Lesson.student_subject_id == subject.id,
                Lesson.is_paid == False,
                Lesson.is_rolled_back == False,
                Lesson.is_trial == False,
                Lesson.outcome.in_(['CONDUCTED', 'CHARGED', 'CUSTOM']),
            ).scalar()
            subject.hour_left = round(prepaid - float(debt or 0), 2)
            if subject.subject:
                labels.append(subject.subject.abbreviation)
            if subject.tutor and subject.tutor.full_name not in names:
                names.append(subject.tutor.full_name)
        student.subject_labels = ', '.join(labels)
        student.tutor_names = ', '.join(names)

    return render_template('students/list.html', title='Ученики', students=students)

@students_bp.route('/<int:student_id>')
@login_required
def view_student(student_id):
    """Карточка ученика"""
    if current_user.role not in ['MANAGER', 'DIRECTOR', 'TUTOR', 'STUDENT', 'PARENT']:
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('dashboard.index'))
    
    student = Student.query.get_or_404(student_id)

    if current_user.role in ('STUDENT', 'PARENT') and current_user.student_id != student.id:
        flash('Это не ваш профиль', 'danger')
        return redirect(url_for('dashboard.index'))
    
    # Проверка доступа
    if current_user.role == 'MANAGER' and student.manager_id != current_user.id:
        flash('Этот ученик не принадлежит вам', 'danger')
        return redirect(url_for('students.list_students'))
    
    if current_user.role == 'TUTOR':
        has_subject = StudentSubject.query.filter_by(
            student_id=student.id,
            tutor_id=current_user.id
        ).first()
        if not has_subject:
            flash('У вас нет предметов у этого ученика', 'danger')
            return redirect(url_for('students.list_students'))
    
    if current_user.role in ('MANAGER', 'DIRECTOR', 'STUDENT') and (
        not student.family_access_code or not student.is_family_code_valid()
    ):
        if not User.query.filter_by(student_id=student.id, role='PARENT').first():
            student.generate_family_code()
            db.session.commit()

    # Добавляем категорию спреда
    for subject in student.subjects:
        subject.spread_category = get_spread_category(subject.spread)
    
    # Получаем все занятия
    lessons = Lesson.query.filter_by(student_id=student.id).order_by(
        Lesson.scheduled_at.desc()
    ).all()
    
    # Получаем предметы и репетиторов для модального окна
    subjects = SubjectCatalog.query.filter_by(is_active=True).all()
    tutors = User.query.filter_by(role='TUTOR', is_active=True).all()
    
    return render_template('students/detail.html', 
                         student=student, 
                         lessons=lessons,
                         subjects=subjects,
                         tutors=tutors)

@students_bp.route('/create', methods=['GET', 'POST'])
@login_required
def create_student():
    """Создание ученика"""
    if current_user.role != 'MANAGER':
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('dashboard.index'))
    
    if request.method == 'POST':
        full_name = request.form.get('full_name')
        phone = request.form.get('phone')
        messenger = request.form.get('messenger')
        parent_name = request.form.get('parent_name')
        parent_phone = request.form.get('parent_phone')
        source = request.form.get('source')
        subject_id = request.form.get('subject_id')
        tutor_id = request.form.get('tutor_id')
        work_type = request.form.get('work_type')
        client_price = request.form.get('client_price')
        
        # Валидация
        if not full_name or not source or not subject_id or not tutor_id or not work_type or not client_price:
            flash('Заполните обязательные поля', 'danger')
            return redirect(url_for('students.create_student'))
        
        tutor = User.query.get(tutor_id)
        if not tutor or tutor.role != 'TUTOR':
            flash('Репетитор не найден', 'danger')
            return redirect(url_for('students.create_student'))
        
        subject = SubjectCatalog.query.get(subject_id)
        if not subject:
            flash('Предмет не найден', 'danger')
            return redirect(url_for('students.create_student'))
        
        # Получаем ставку из карты ставок
        tutor_rate = RateService.get_rate(tutor_id, work_type, subject_id)
        if tutor_rate == 0:
            flash('У репетитора не настроена ставка для этого предмета', 'danger')
            return redirect(url_for('students.create_student'))
        
        try:
            student = Student(
                full_name=full_name,
                phone=phone,
                messenger=messenger,
                manager_id=current_user.id,
                source=source,
                parent_name=parent_name,
                parent_phone=parent_phone,
                status=StudentStatus.NEW.value,
                grade=request.form.get('grade', type=int)
            )
            db.session.add(student)
            db.session.flush()
            from app.services.balance_service import BalanceService
            BalanceService.create_client_wallet(student.id)
            BalanceService.create_student_subject(
                student_id=student.id,
                subject_id=subject.id,
                tutor_id=tutor.id,
                work_type=work_type,
                client_price=int(client_price),
            )
            db.session.commit()
        except ValueError as e:
            db.session.rollback()
            flash(str(e), 'danger')
            return redirect(url_for('students.create_student'))
        
        flash(f'Ученик {full_name} создан!', 'success')
        return redirect(url_for('students.view_student', student_id=student.id))
    
    tutors = User.query.filter_by(role='TUTOR', is_active=True).all()
    subjects = SubjectCatalog.query.filter_by(is_active=True).all()
    
    return render_template('students/form.html', tutors=tutors, subjects=subjects)

@students_bp.route('/api/<int:student_id>/subjects', methods=['POST'])
@login_required
def add_subject(student_id):
    """API: Добавить предмет ученику"""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        return jsonify({'error': 'Доступ запрещён'}), 403
    
    data = request.get_json()
    
    subject_id = data.get('subject_id')
    tutor_id = data.get('tutor_id')
    work_type = data.get('work_type')
    client_price = data.get('client_price')
    
    if not all([subject_id, tutor_id, work_type, client_price]):
        return jsonify({'error': 'Заполните все поля'}), 400
    
    student = Student.query.get(student_id)
    if not student:
        return jsonify({'error': 'Ученик не найден'}), 404
    if current_user.role == 'MANAGER' and student.manager_id != current_user.id:
        return jsonify({'error': 'Доступ запрещён'}), 403
    try:
        client_price = int(client_price)
    except (TypeError, ValueError):
        return jsonify({'error': 'Некорректная цена'}), 400
    if client_price <= 0:
        return jsonify({'error': 'Цена должна быть больше нуля'}), 400
    from app.services.balance_service import BalanceService
    try:
        student_subject = BalanceService.create_student_subject(
            student_id=student_id,
            subject_id=int(subject_id),
            tutor_id=int(tutor_id),
            work_type=work_type,
            client_price=client_price,
        )
        db.session.commit()
    except ValueError as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 400

    return jsonify({
        'message': 'Предмет добавлен',
        'student_subject': {
            'id': student_subject.id,
            'subject_id': student_subject.subject_id,
            'tutor_id': student_subject.tutor_id,
            'work_type': student_subject.work_type,
            'client_price': student_subject.client_price,
            'tutor_rate': student_subject.tutor_rate_snapshot,
            'spread': student_subject.spread,
            'spread_category': get_spread_category(student_subject.spread)
        }
    }), 201

@students_bp.route('/api/subjects/<int:subject_id>', methods=['PUT'])
@login_required
def update_subject(subject_id):
    """API: Обновить предмет ученика"""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        return jsonify({'error': 'Доступ запрещён'}), 403
    
    data = request.get_json()
    student_subject = StudentSubject.query.get_or_404(subject_id)
    
    if 'client_price' in data:
        student_subject.client_price = int(data['client_price'])
        student_subject.spread = student_subject.client_price - student_subject.tutor_rate_snapshot
    
    if 'tutor_rate' in data:
        student_subject.tutor_rate_snapshot = int(data['tutor_rate'])
        student_subject.spread = student_subject.client_price - student_subject.tutor_rate_snapshot
    
    if 'is_active' in data:
        student_subject.is_active = bool(data['is_active'])
    
    db.session.commit()
    
    return jsonify({
        'message': 'Предмет обновлён',
        'student_subject': {
            'id': student_subject.id,
            'client_price': student_subject.client_price,
            'tutor_rate': student_subject.tutor_rate_snapshot,
            'spread': student_subject.spread,
            'spread_category': get_spread_category(student_subject.spread)
        }
    }), 200

@students_bp.route('/api/lessons/<int:lesson_id>/rollback', methods=['POST'])
@login_required
def rollback_lesson(lesson_id):
    """API: Откатить занятие"""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        return jsonify({'error': 'Только руководитель может откатить занятие'}), 403
    
    data = request.get_json()
    reason = data.get('reason', '')
    
    if len(reason) < 30:
        return jsonify({'error': 'Причина должна содержать минимум 30 символов'}), 400
    
    from app.services.lesson_service import LessonService
    try:
        LessonService.rollback_lesson(lesson_id, current_user, reason)
        db.session.commit()
    except ValueError as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 400
    except PermissionError as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 403

    return jsonify({
        'message': 'Занятие откачено'
    }), 200

def get_spread_category(spread):
    """Определить категорию спреда"""
    if spread < 1200:
        return 'danger'
    elif spread < 1600:
        return 'weak'
    elif spread < 2200:
        return 'medium'
    else:
        return 'strong'