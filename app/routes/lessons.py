from datetime import datetime, date, timedelta
from flask import (
    Blueprint, render_template, request, flash, redirect, url_for,
    jsonify, abort
)
from flask_login import login_required, current_user
from app import db
from app.models import (
    User, StudentSubject, Lesson, Series, LessonLog,
    Student, ChangeRequest
)
from app.models.enums import Role, LessonOutcome, WorkType
from app.services.lesson_service import LessonService
from app.services.plan_service import PlanService, month_label, shift_month
from app.utils.datetime_utils import DateTimeUtils
from app.utils.csrf import CSRFProtection

lessons_bp = Blueprint('lessons', __name__)

RU_DOW = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']
RU_MON = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня',
          'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря']

DOW_FULL = ['Понедельник', 'Вторник', 'Среда', 'Четверг',
            'Пятница', 'Суббота', 'Воскресенье']

STAFF_ROLES = (Role.TUTOR.value, Role.MANAGER.value, Role.DIRECTOR.value)


# ======================================================================
# ВСПОМОГАТЕЛЬНЫЕ
# ======================================================================

def _parse_date(s, fallback=None):
    if not s:
        return fallback or date.today()
    try:
        return datetime.strptime(s, '%Y-%m-%d').date()
    except (ValueError, TypeError):
        return fallback or date.today()


def _week_start(d):
    """Понедельник недели, в которую попадает d."""
    return d - timedelta(days=(d.weekday()))


def _period_bounds(cur, mode):
    """
    Возвращает (start_dt, end_dt, days) — список date-объектов,
    которые нужно отрисовать.
    """
    if mode == 'day':
        start = cur
        end = cur
    elif mode == 'week':
        start = _week_start(cur)
        end = start + timedelta(days=6)
    else:  # month — 6 недель от понедельника недели с 1-м числом
        first = cur.replace(day=1)
        start = _week_start(first)
        end = start + timedelta(days=41)

    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]

    start_dt = datetime.combine(start, datetime.min.time())
    end_dt = datetime.combine(end, datetime.max.time())
    return start_dt, end_dt, days


def _navigate(cur, mode, direction):
    """Сдвиг даты на один период."""
    if mode == 'day':
        return cur + timedelta(days=direction)
    if mode == 'week':
        return cur + timedelta(weeks=direction)
    # month: сдвигаем на месяц вперёд/назад, сохраняя день=1
    if direction > 0:
        return (cur.replace(day=28) + timedelta(days=4)).replace(day=1)
    return (cur.replace(day=1) - timedelta(days=1)).replace(day=1)


def _label(cur, mode):
    if mode == 'day':
        return f'{DOW_FULL[cur.weekday()]}, {cur.day} {RU_MON[cur.month - 1]}'
    if mode == 'week':
        start = _week_start(cur)
        end = start + timedelta(days=6)
        if start.month == end.month:
            return f'{start.day} – {end.day} {RU_MON[end.month - 1]} {end.year}'
        return (f'{start.day} {RU_MON[start.month - 1]} – '
                f'{end.day} {RU_MON[end.month - 1]} {end.year}')
    return f'{RU_MON[cur.month - 1].capitalize()} {cur.year}'


def _nav_url(cur, mode, direction, filter_type, tutor_id):
    new_date = _navigate(cur, mode, direction)
    args = {'mode': mode, 'date': new_date.isoformat(), 'filter': filter_type}
    if tutor_id:
        args['tutor_id'] = tutor_id
    return url_for('lessons.calendar', **args)


def _base_url(cur, mode, filter_type, tutor_id):
    args = {'mode': mode, 'date': cur.isoformat(), 'filter': filter_type}
    if tutor_id:
        args['tutor_id'] = tutor_id
    return args


def _lesson_to_dict(l):
    """Обёртка над LessonService.format_lesson — добавляет date-объект и duration."""
    d = LessonService.format_lesson(l)
    dt = l.scheduled_at
    d['start_dt'] = dt
    d['start_date'] = dt.date()
    d['start_hour'] = dt.hour
    d['start_minute'] = dt.minute
    d['time_str'] = dt.strftime('%H:%M')

    # ⚠️ Алиас для обратной совместимости с календарём
    d['duration'] = float(l.duration_hours)

    d['student_short'] = (l.student.full_name.split()[0]
                          if l.student and l.student.full_name else '—')
    d['tutor_short'] = (l.tutor.full_name.split()[0]
                        if l.tutor and l.tutor.full_name else '—')
    d['student'] = d.get('student_name') or '—'
    d['subject'] = d.get('subject_name') or '—'
    d['tutor'] = d.get('tutor_name') or '—'
    subject = l.student_subject.subject if l.student_subject else None
    d['color'] = subject.color_hex if subject and subject.color_hex else ''
    d['price'] = l.student_subject.client_price if l.student_subject else None
    return d


def _build_ctx(cur, mode, filter_type, tutor_id):
    """Общий конструктор контекста для всех вью календаря."""
    start_dt, end_dt, days = _period_bounds(cur, mode)

    lessons = LessonService.get_lessons(
        start_dt=start_dt, end_dt=end_dt,
        user=current_user, filter_type=filter_type, tutor_id=tutor_id,
    )
    lessons_data = [_lesson_to_dict(l) for l in lessons]

    by_date = {}
    for l in lessons_data:
        by_date.setdefault(l['start_date'], []).append(l)

    # Окно часов
    min_hour, max_hour = 8, 22
    for l in lessons_data:
        h_end = l['start_hour'] + int(l['duration'] + 0.999)
        if l['start_hour'] < min_hour:
            min_hour = l['start_hour']
        if h_end > max_hour:
            max_hour = h_end
    if min_hour > 8:
        min_hour = 8
    if max_hour < 22:
        max_hour = 22

    # Справочники
    tutors = []
    if current_user.role == Role.DIRECTOR.value:
        tutors = (User.query.filter_by(role='TUTOR', is_active=True)
                  .order_by(User.full_name).all())

    student_subjects = []
    if current_user.role == Role.TUTOR.value:
        student_subjects = (StudentSubject.query
                            .filter_by(tutor_id=current_user.id, is_active=True)
                            .all())
    elif current_user.role == Role.DIRECTOR.value:
        student_subjects = StudentSubject.query.filter_by(is_active=True).all()
    elif current_user.role == Role.MANAGER.value:
        # менеджер может создавать занятия только для своих учеников
        student_subjects = (StudentSubject.query
                            .join(Student, StudentSubject.student_id == Student.id)
                            .filter(Student.manager_id == current_user.id,
                                    StudentSubject.is_active.is_(True))
                            .all())

    today = date.today()
    today_lessons = by_date.get(today, [])

    viewer_tz = DateTimeUtils.viewer_timezone()

    def _wall(dt):
        local = DateTimeUtils.to_user_timezone(dt, viewer_tz)
        if local is None:
            return dt.date().isoformat(), dt.hour * 60 + dt.minute
        return local.date().isoformat(), local.hour * 60 + local.minute

    module_lessons = []
    for lesson in lessons:
        day, minutes = _wall(lesson.scheduled_at)
        subject = lesson.student_subject.subject if lesson.student_subject else None
        module_lessons.append({
            'id': lesson.id,
            'date': day,
            'minutes': minutes,
            'duration': float(lesson.duration_hours or 1),
            'student': lesson.student.full_name if lesson.student else 'Гость',
            'subject': subject.full_name if subject else 'Пробное',
            'tutor': lesson.tutor.full_name if lesson.tutor else '—',
            'color': subject.color_hex if subject and subject.color_hex else '',
            'outcome': lesson.outcome or '',
            'is_trial': bool(lesson.is_trial),
            'is_paid': bool(lesson.is_paid),
            'meeting_link': lesson.meeting_link or '',
            'comment': lesson.comment or '',
            'price': lesson.student_subject.client_price if lesson.student_subject else None,
        })

    subjects = []
    for ss in student_subjects:
        if not ss.student or not ss.subject:
            continue
        subjects.append({
            'id': ss.id,
            'label': f'{ss.student.full_name} · {ss.subject.full_name}',
            'price': ss.client_price,
        })

    module = {
        'mode': mode,
        'date': cur.isoformat(),
        'tutorId': tutor_id or '',
        'canCreate': current_user.role in STAFF_ROLES,
        'role': current_user.role,
        'timezone': DateTimeUtils.viewer_timezone(),
        'lessons': module_lessons,
        'subjects': subjects,
        'tutors': [{'id': t.id, 'name': t.full_name} for t in tutors],
    }

    return dict(
        mode=mode, cur=cur, filter_type=filter_type, tutor_id=tutor_id,
        days=days, by_date=by_date, min_hour=min_hour, max_hour=max_hour,
        tutors=tutors, student_subjects=student_subjects,
        today=today,
        focus_date=today,
        focus_lessons=today_lessons,
        label=_label(cur, mode),
        prev_url=_nav_url(cur, mode, -1, filter_type, tutor_id),
        next_url=_nav_url(cur, mode, +1, filter_type, tutor_id),
        today_url=url_for('lessons.calendar',
                          **_base_url(date.today(), mode, filter_type, tutor_id)),
        RU_DOW=RU_DOW, RU_MON=RU_MON, DOW_FULL=DOW_FULL,
        module=module,
    )


# ======================================================================
# ОСНОВНАЯ СТРАНИЦА
# ======================================================================

@lessons_bp.route('/')
@login_required
def calendar():
    mode = request.args.get('mode', 'week')
    if mode not in ('day', 'week', 'month'):
        mode = 'week'

    cur = _parse_date(request.args.get('date'))
    filter_type = request.args.get('filter', 'all')
    tutor_id = request.args.get('tutor_id', type=int)

    ctx = _build_ctx(cur, mode, filter_type, tutor_id)

    # ВАЖНО: порядок проверок. _partial=head должен быть ДО полного рендера.
    partial = request.args.get('_partial')
    if partial == 'head':
        return render_template('lessons/_head.html', **ctx)
    if partial == 'grid':
        return render_template(f'lessons/_{mode}.html', **ctx)
    if partial == 'panel':
        return render_template('lessons/_panel_summary.html', **ctx)

    ctx['next_month'] = shift_month(date.today().strftime('%Y-%m'), 1)
    return render_template('lessons/calendar.html', **ctx)


@lessons_bp.route('/_data')
@login_required
def module_data():
    """JSON для CalendarModule: занятия выбранного периода."""
    mode = request.args.get('mode', 'week')
    if mode not in ('day', 'week', 'month'):
        mode = 'week'
    cur = _parse_date(request.args.get('date'))
    filter_type = request.args.get('filter', 'all')
    tutor_id = request.args.get('tutor_id', type=int)
    ctx = _build_ctx(cur, mode, filter_type, tutor_id)
    return jsonify(ctx['module'])


def _wants_json():
    return request.headers.get('X-Requested-With') == 'XMLHttpRequest'


def _done(message, error=None, extra=None):
    """Ответ формы календаря: JSON для модуля или редирект со вспышкой."""
    if _wants_json():
        if error:
            return jsonify({'ok': False, 'error': error}), 400
        payload = {'ok': True, 'message': message}
        if extra:
            payload.update(extra)
        return jsonify(payload)
    if error:
        flash(error, 'danger')
    else:
        flash(message, 'success')
    return redirect(_back_url(request))


# ======================================================================
# ПРАВАЯ ПАНЕЛЬ
# ======================================================================

@lessons_bp.route('/_panel')
@login_required
def panel():
    """Правая панель: сводка, форма создания или форма занятия."""
    mode = request.args.get('mode', 'week')
    cur = _parse_date(request.args.get('date'))
    filter_type = request.args.get('filter', 'all')
    tutor_id = request.args.get('tutor_id', type=int)

    # 1) Панель конкретного занятия
    lesson_id = request.args.get('lesson_id', type=int)
    if lesson_id:
        lesson = Lesson.query.get_or_404(lesson_id)

        # TUTOR — только свои
        if current_user.role == Role.TUTOR.value and lesson.tutor_id != current_user.id:
            abort(403)

        # MANAGER — только ученики его
        if current_user.role == Role.MANAGER.value:
            student = lesson.student
            if not student or student.manager_id != current_user.id:
                abort(403)

        # STUDENT — только своё
        if current_user.role == Role.STUDENT.value:
            student = Student.query.filter_by(email=current_user.email).first()
            if not student or lesson.student_id != student.id:
                abort(403)

        # PARENT — только своего ребёнка
        if current_user.role == Role.PARENT.value:
            if not current_user.student_id or lesson.student_id != current_user.student_id:
                abort(403)

        # GUEST / HR — смотреть нельзя
        if current_user.role in (Role.GUEST.value, Role.HR.value):
            abort(403)

        l = _lesson_to_dict(lesson)
        return render_template(
            'lessons/_panel_lesson.html',
            lesson=l,
            mode=mode, cur=cur, filter_type=filter_type, tutor_id=tutor_id,
        )

    # 2) Панель создания — только для staff
    if request.args.get('create') == '1':
        if current_user.role not in STAFF_ROLES:
            abort(403)

        date_str = request.args.get('date', cur.isoformat())
        time_str = request.args.get('time')

        student_subjects = []
        if current_user.role == Role.TUTOR.value:
            student_subjects = (StudentSubject.query
                                .filter_by(tutor_id=current_user.id, is_active=True)
                                .all())
        elif current_user.role == Role.DIRECTOR.value:
            student_subjects = StudentSubject.query.filter_by(is_active=True).all()
        elif current_user.role == Role.MANAGER.value:
            student_subjects = (StudentSubject.query
                                .join(Student, StudentSubject.student_id == Student.id)
                                .filter(Student.manager_id == current_user.id,
                                        StudentSubject.is_active.is_(True))
                                .all())

        return render_template(
            'lessons/_panel_form.html',
            student_subjects=student_subjects,
            preset_date=date_str,
            preset_time=time_str or '10:00',
            mode=mode, cur=cur, filter_type=filter_type, tutor_id=tutor_id,
        )

    # 3) Сводка дня (по умолчанию)
    ctx = _build_ctx(cur, mode, filter_type, tutor_id)

    if mode == 'day':
        focus = cur
    else:
        focus = date.today()

    ctx['focus_date'] = focus
    ctx['focus_lessons'] = ctx['by_date'].get(focus, [])

    return render_template('lessons/_panel_summary.html', **ctx)


# ======================================================================
# ДЕЙСТВИЯ НАД ЗАНЯТИЕМ
# ======================================================================

@lessons_bp.route('/create', methods=['POST'])
@login_required
def create_lesson():
    if current_user.role not in STAFF_ROLES:
        abort(403)

    ss_id = request.form.get('student_subject_id', type=int)
    date_str = request.form.get('date')
    time_str = request.form.get('time')
    duration = request.form.get('duration_hours', type=float) or 1.0
    is_trial = request.form.get('is_trial') == 'on'
    meeting_link = (request.form.get('meeting_link') or '').strip()[:500]
    comment = (request.form.get('comment') or '').strip()[:500]
    mark_paid = request.form.get('is_paid') == 'on'

    repeat = request.form.get('repeat') == 'on'
    repeat_until = request.form.get('repeat_until')

    if not ss_id or not date_str or not time_str:
        return _done('', 'Заполните обязательные поля')

    try:
        scheduled_at = DateTimeUtils.parse_wall(f'{date_str} {time_str}')
    except ValueError:
        return _done('', 'Неверный формат даты/времени')

    if scheduled_at is None:
        return _done('', 'Неверный формат даты/времени')

    if duration < 1 / 6:
        duration = 1 / 6
    if duration > 8:
        duration = 8

    try:
        if repeat and current_user.role == Role.TUTOR.value:
            proposals = PlanService.propose_month(
                current_user,
                student_subject_id=ss_id,
                scheduled_at=scheduled_at,
                duration_hours=duration,
                is_trial=is_trial,
                meeting_link=meeting_link,
                comment=comment,
            )
            return _done(
                f'На {month_label(proposals[0].month_key)} отправлено {len(proposals)} занятий. '
                f'Руководитель примет их выборочно или все сразу.',
                extra={'proposal_ids': [row.id for row in proposals]},
            )

        moments = [scheduled_at]
        if repeat and repeat_until:
            until = datetime.strptime(repeat_until, '%Y-%m-%d').date()
            cursor = scheduled_at
            moments = []
            while cursor.date() <= until and len(moments) < 60:
                moments.append(cursor)
                cursor = cursor + timedelta(weeks=1)
            if not moments:
                return _done('', 'Дата повтора раньше начала')

        created = []
        for moment in moments:
            lesson = LessonService.create_lesson(
                student_subject_id=ss_id,
                scheduled_at=moment,
                user=current_user,
                duration_hours=duration,
                is_trial=False,
            )
            if is_trial:
                lesson.is_trial = True
            if meeting_link:
                lesson.meeting_link = meeting_link
            if comment:
                lesson.comment = comment
            if mark_paid:
                lesson.is_paid = True
            created.append(lesson.id)
        db.session.commit()
    except (ValueError, PermissionError) as e:
        db.session.rollback()
        return _done('', str(e))
    except Exception:
        db.session.rollback()
        raise

    if len(created) > 1:
        return _done(f'Создана серия из {len(created)} занятий', extra={'ids': created})
    return _done('Занятие создано', extra={'ids': created})


@lessons_bp.route('/plan')
@login_required
def month_plan():
    if current_user.role != Role.DIRECTOR.value:
        abort(403)
    return render_template('lessons/plan.html', groups=PlanService.pending_groups())


@lessons_bp.route('/plan/accept', methods=['POST'])
@login_required
@CSRFProtection.require_csrf
def accept_plan():
    if current_user.role != Role.DIRECTOR.value:
        abort(403)
    ids = request.form.getlist('ids', type=int)
    take_all = request.form.get('all') == '1'
    tutor_id = request.form.get('tutor_id', type=int)
    month = (request.form.get('month') or '').strip()
    try:
        count = PlanService.accept(
            current_user,
            ids=None if take_all else ids,
            tutor_id=tutor_id if take_all else None,
            month=month if take_all else None,
        )
    except (ValueError, PermissionError) as exc:
        flash(str(exc), 'error')
        return redirect(url_for('lessons.month_plan'))
    flash(f'В расписание принято занятий: {count}', 'success')
    return redirect(url_for('lessons.month_plan'))


@lessons_bp.route('/plan/reject', methods=['POST'])
@login_required
@CSRFProtection.require_csrf
def reject_plan():
    if current_user.role != Role.DIRECTOR.value:
        abort(403)
    ids = request.form.getlist('ids', type=int)
    try:
        count = PlanService.reject(current_user, ids)
    except (ValueError, PermissionError) as exc:
        flash(str(exc), 'error')
        return redirect(url_for('lessons.month_plan'))
    flash(f'Отклонено предложений: {count}', 'success')
    return redirect(url_for('lessons.month_plan'))


@lessons_bp.route('/plan/copy', methods=['POST'])
@login_required
@CSRFProtection.require_csrf
def copy_month():
    if current_user.role != Role.TUTOR.value:
        abort(403)
    target = (request.form.get('month') or '').strip()
    if len(target) != 7 or target[4] != '-':
        flash('Укажите месяц', 'error')
        return redirect(url_for('lessons.calendar'))
    try:
        created = PlanService.copy_previous_month(current_user, target)
    except (ValueError, PermissionError) as exc:
        flash(str(exc), 'error')
        return redirect(url_for('lessons.calendar'))
    flash(
        f'На {month_label(target)} отправлено {len(created)} занятий из прошлого месяца. '
        f'Руководитель примет их выборочно или все сразу.',
        'success',
    )
    return redirect(url_for('lessons.calendar'))


@lessons_bp.route('/<int:lesson_id>/close', methods=['POST'])
@login_required
def close_lesson(lesson_id):
    if current_user.role not in STAFF_ROLES:
        abort(403)

    outcome = request.form.get('outcome')
    comment = request.form.get('comment', '')

    try:
        LessonService.close_lesson(lesson_id, current_user, outcome, comment)
        db.session.commit()
    except (ValueError, PermissionError) as e:
        db.session.rollback()
        return _done('', str(e))

    return _done('Занятие закрыто')


@lessons_bp.route('/<int:lesson_id>/move', methods=['POST'])
@login_required
def move_lesson(lesson_id):
    if current_user.role not in STAFF_ROLES:
        abort(403)

    date_str = request.form.get('date')
    time_str = request.form.get('time')
    reason = request.form.get('reason', '')

    try:
        new_dt = DateTimeUtils.parse_wall(f'{date_str} {time_str}')
        if new_dt is None:
            return _done('', 'Неверный формат даты/времени')
        LessonService.move_lesson(lesson_id, current_user, new_dt, reason)
        db.session.commit()
    except (ValueError, PermissionError) as e:
        db.session.rollback()
        return _done('', str(e))

    return _done('Занятие перенесено')


@lessons_bp.route('/<int:lesson_id>/cancel', methods=['POST'])
@login_required
def cancel_lesson(lesson_id):
    if current_user.role not in STAFF_ROLES:
        abort(403)

    reason = request.form.get('reason', '')

    try:
        LessonService.cancel_lesson(lesson_id, current_user, reason)
        db.session.commit()
    except (ValueError, PermissionError) as e:
        db.session.rollback()
        return _done('', str(e))

    return _done('Занятие отменено')


# ======================================================================
# ЗАПРОС ПЕРЕНОСА (для STUDENT / PARENT)
# ======================================================================

@lessons_bp.route('/<int:lesson_id>/request-move', methods=['POST'])
@login_required
def request_move(lesson_id):
    """Клиент (ученик/родитель) запрашивает перенос занятия."""
    if current_user.role not in (Role.STUDENT.value, Role.PARENT.value):
        abort(403)

    lesson = Lesson.query.get_or_404(lesson_id)

    # Проверяем, что это занятие этого клиента
    if current_user.role == Role.STUDENT.value:
        student = Student.query.filter_by(email=current_user.email).first()
        if not student or lesson.student_id != student.id:
            abort(403)
    elif current_user.role == Role.PARENT.value:
        if not current_user.student_id or lesson.student_id != current_user.student_id:
            abort(403)

    date_str = request.form.get('date')
    time_str = request.form.get('time')
    reason = request.form.get('reason', '').strip()

    if not date_str or not time_str:
        flash('Укажите новую дату и время', 'danger')
        return redirect(_back_url(request))

    if len(reason) < 30:
        flash('Опишите причину (мин. 30 символов)', 'danger')
        return redirect(_back_url(request))

    try:
        new_dt = DateTimeUtils.parse_wall(f'{date_str} {time_str}')
    except ValueError:
        flash('Неверный формат даты/времени', 'danger')
        return redirect(_back_url(request))

    # Создаём ChangeRequest — он попадёт менеджеру/директору
    cr = ChangeRequest(
        user_id=current_user.id,
        manager_id=lesson.tutor.manager_id if lesson.tutor else None,
        field_name='lesson_move',
        field_name_ru='Перенос занятия',
        current_value=lesson.scheduled_at.isoformat(),
        requested_value=new_dt.isoformat(),
        reason=f'Занятие #{lesson.id}: {reason}',
        status='pending',
    )
    db.session.add(cr)
    db.session.commit()

    flash('Запрос на перенос отправлен. Ожидайте подтверждения.', 'success')
    return redirect(_back_url(request))


def _back_url(request):
    """Куда вернуться после POST — обратно на календарь с сохранением состояния."""
    mode = request.form.get('_mode', 'week')
    date_str = request.form.get('_date') or date.today().isoformat()
    filter_type = request.form.get('_filter', 'all')
    tutor_id = request.form.get('_tutor_id', type=int)
    args = {'mode': mode, 'date': date_str, 'filter': filter_type}
    if tutor_id:
        args['tutor_id'] = tutor_id
    return url_for('lessons.calendar', **args)


# ======================================================================
# ИСТОРИЯ (для директора)
# ======================================================================

@lessons_bp.route('/<int:lesson_id>/history')
@login_required
def lesson_history(lesson_id):
    if current_user.role != Role.DIRECTOR.value:
        abort(403)

    lesson = Lesson.query.get_or_404(lesson_id)
    logs = (LessonLog.query
            .filter_by(lesson_id=lesson_id)
            .order_by(LessonLog.created_at.desc())
            .all())

    return render_template(
        'lessons/history.html',
        lesson=lesson,
        logs=logs,
        LessonService=LessonService,
    )