from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from werkzeug.security import generate_password_hash
from app import db
from app.models import User, SubjectCatalog, TutorSubject, StudentSubject
from app.models.enums import Role
from app.services.rate_service import RateService

hr_bp = Blueprint('hr', __name__)


def _require_hr():
    """Проверка доступа: HR, DIRECTOR, MANAGER."""
    return current_user.role in [Role.HR.value, Role.DIRECTOR.value, Role.MANAGER.value]


# ============================================================
# Список репетиторов (HR-панель)
# ============================================================

@hr_bp.route('/tutors')
@login_required
def list_tutors():
    """Список репетиторов для HR."""
    if not _require_hr():
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('dashboard.index'))

    tutors = User.query.filter_by(role=Role.TUTOR.value).order_by(User.full_name).all()

    return render_template('hr/tutors/list.html', tutors=tutors)


# ============================================================
# Создание репетитора
# ============================================================

@hr_bp.route('/tutors/create', methods=['GET', 'POST'])
@login_required
def create_tutor():
    """Создание репетитора (HR-панель). Ставки задаёт менеджер позже."""
    if not _require_hr():
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('dashboard.index'))

    subjects = SubjectCatalog.query.filter_by(is_active=True).order_by(
        SubjectCatalog.full_name
    ).all()

    if request.method == 'POST':
        import json

        email = (request.form.get('email') or '').strip().lower()
        full_name = (request.form.get('full_name') or '').strip()
        phone = (request.form.get('phone') or '').strip()
        timezone = request.form.get('timezone', 'Europe/Moscow')
        telegram = (request.form.get('telegram') or '').strip().lstrip('@') or None
        display_name = (request.form.get('display_name') or '').strip() or None

        # Предметы (JSON-строка из формы)
        subjects_json = request.form.get('subjects_json', '[]')
        try:
            subjects_data = json.loads(subjects_json)
        except Exception:
            subjects_data = []

        # --- Валидация ---
        errors = []
        if not email:
            errors.append('Email обязателен')
        if not full_name:
            errors.append('ФИО обязательно')
        if not subjects_data:
            errors.append('Добавьте хотя бы один предмет')
        if email and User.query.filter_by(email=email).first():
            errors.append('Пользователь с таким email уже существует')

        subject_ids = [int(s.get('subject_id')) for s in subjects_data if s.get('subject_id')]
        if len(subject_ids) != len(set(subject_ids)):
            errors.append('Один и тот же предмет нельзя добавить дважды')

        if errors:
            for e in errors:
                flash(e, 'danger')
            return render_template(
                'hr/tutors/form.html',
                subjects=subjects,
                tutor=None,
                form_data=request.form,
                form_subjects=subjects_data,
            )

        # --- Создаём пользователя ---
        tutor = User(
            email=email,
            password_hash=generate_password_hash('123456'),  # временный пароль
            full_name=full_name,
            role=Role.TUTOR.value,
            is_active=True,
            manager_id=current_user.id if current_user.role == Role.MANAGER.value else None,
            phone=phone,
            timezone=timezone,
            telegram=telegram,
            display_name=display_name or full_name,
        )
        db.session.add(tutor)
        db.session.flush()

        # --- Добавляем предметы (без ставок!) ---
        for idx, item in enumerate(subjects_data):
            sid = item.get('subject_id')
            if not sid:
                continue

            subject = SubjectCatalog.query.get(int(sid))
            if not subject:
                continue

            db.session.add(TutorSubject(
                tutor_id=tutor.id,
                subject_id=subject.id,
                is_primary=(idx == 0),  # первый — основной
                hourly_rate=None,       # ставку задаст менеджер в карте ставок
                is_active=True,
            ))

        # Синхронизируем старое поле User.subject
        db.session.flush()
        tutor.subject = tutor.primary_subject_name

        db.session.commit()

        flash(
            f'Репетитор {full_name} создан. '
            f'Ставки по предметам настраиваются в карте ставок ведущим менеджером.',
            'success'
        )
        return redirect(url_for('tutors.tutor_detail', tutor_id=tutor.id))

    # GET
    return render_template(
        'hr/tutors/form.html',
        subjects=subjects,
        tutor=None,
        form_data=None,
        form_subjects=[],
    )


# ============================================================
# Редактирование репетитора
# ============================================================

@hr_bp.route('/tutors/<int:tutor_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_tutor(tutor_id):
    """
    Редактирование репетитора (HR-панель).
    Редактируются: ФИО, отображаемое имя, телефон, Telegram, часовой пояс, предметы.
    Ставки — НЕ редактируются здесь (сохраняются существующие).
    """
    if not _require_hr():
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('dashboard.index'))

    tutor = User.query.get_or_404(tutor_id)
    if tutor.role != Role.TUTOR.value:
        flash('Это не репетитор', 'danger')
        return redirect(url_for('hr.list_tutors'))

    subjects = SubjectCatalog.query.filter_by(is_active=True).order_by(
        SubjectCatalog.full_name
    ).all()

    if request.method == 'POST':
        import json

        tutor.full_name = (request.form.get('full_name') or '').strip() or tutor.full_name
        tutor.phone = (request.form.get('phone') or '').strip()
        tutor.timezone = request.form.get('timezone', tutor.timezone)
        tutor.telegram = (request.form.get('telegram') or '').strip().lstrip('@') or None
        tutor.display_name = (request.form.get('display_name') or '').strip() or tutor.full_name

        # Предметы
        subjects_json = request.form.get('subjects_json', '[]')
        try:
            subjects_data = json.loads(subjects_json)
        except Exception:
            subjects_data = []

        subject_ids = [int(s.get('subject_id')) for s in subjects_data if s.get('subject_id')]
        if len(subject_ids) != len(set(subject_ids)):
            flash('Один и тот же предмет нельзя добавить дважды', 'danger')
            return redirect(url_for('hr.edit_tutor', tutor_id=tutor.id))

        if not subjects_data:
            flash('У репетитора должен быть хотя бы один предмет', 'danger')
            return redirect(url_for('hr.edit_tutor', tutor_id=tutor.id))

        # Сохраняем существующие ставки перед удалением
        existing_rates = {
            ts.subject_id: ts.hourly_rate
            for ts in TutorSubject.query.filter_by(tutor_id=tutor.id).all()
        }

        # Пересоздаём связи
        TutorSubject.query.filter_by(tutor_id=tutor.id).delete()
        db.session.flush()

        for idx, item in enumerate(subjects_data):
            sid = item.get('subject_id')
            if not sid:
                continue
            sid = int(sid)
            db.session.add(TutorSubject(
                tutor_id=tutor.id,
                subject_id=sid,
                is_primary=(idx == 0),
                hourly_rate=existing_rates.get(sid),  # сохраняем старую ставку
                is_active=True,
            ))

        db.session.flush()
        tutor.subject = tutor.primary_subject_name
        db.session.commit()

        flash('Данные репетитора обновлены', 'success')
        return redirect(url_for('tutors.tutor_detail', tutor_id=tutor.id))

    # GET — предзаполняем предметы
    form_subjects = [
        {'subject_id': ts.subject_id}
        for ts in tutor.tutor_subjects if ts.is_active
    ]
    return render_template(
        'hr/tutors/form.html',
        subjects=subjects,
        tutor=tutor,
        form_data=None,
        form_subjects=form_subjects,
    )