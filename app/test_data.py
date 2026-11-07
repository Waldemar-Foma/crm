from app import db
from app.models import (
    User, Student, StudentSubject, SubjectCatalog,
    Lesson, LessonLog, Series, Homework,
    Lead,
    ClientWallet, TutorWallet, TochkaTransaction,
    ConsoleWeeklyTask, ConsolePayoutBatch, AuditLog,
    DocumentAcceptanceLog, ManagerInviteCode,
    GuestAccount, GuestSession,
    Notification, ChangeRequest, SupportTicket,
    Task, FunnelDaily, SystemSettings, RateCard,
    TutorSubject,
)
from app.models.enums import (
    Role, WorkType, Messenger,
    LeadStatus, LeadOutcome, LeadTariff,
    LessonOutcome, StudentStatus, HomeworkStatus, TaskStatus,
    PayoutStatus, ConsoleTaskStatus, ConsoleBatchStatus,
    AuditAction, DocumentType, TochkaOperationType, TochkaPaymentStatus
)
from app.services.balance_service import BalanceService
from werkzeug.security import generate_password_hash
from datetime import datetime, timedelta
from decimal import Decimal
import random


# ============================================================
# HELPERS
# ============================================================

def _dt(days=0, hours=0, minutes=0):
    return datetime.utcnow() + timedelta(days=days, hours=hours, minutes=minutes)


def _d(days=0):
    return (datetime.utcnow() + timedelta(days=days)).date()


def _pswd():
    return generate_password_hash('123456')


# ============================================================
# USERS
# ============================================================

def _create_users():
    users = {}

    # --- DIRECTOR ---
    users['director'] = User.query.filter_by(email='director@crm.ru').first()
    if not users['director']:
        users['director'] = User(
            email='director@crm.ru',
            password_hash=_pswd(),
            full_name='Иван Петров',
            role=Role.DIRECTOR.value,
            is_active=True,
            display_name='Иван Петрович',
            timezone='Europe/Moscow',
            phone='+7 900 000-00-01',
            telegram='@director_petrov',
            telegram_id='100000001',
            telegram_notifications=True,
        )
        db.session.add(users['director'])
        db.session.flush()

    # --- MANAGERS ---
    for key, email, name, active, salary, bonus, premium in [
        ('manager',  'manager@crm.ru',  'Анна Смирнова',      True,  30000, 500, 3000),
        ('manager2', 'manager2@crm.ru', 'Дмитрий Волков',     True,  28000, 400, 2500),
        ('manager3', 'manager3@crm.ru', 'Екатерина Морозова', False, 25000, 350, 0),
    ]:
        users[key] = User.query.filter_by(email=email).first()
        if not users[key]:
            users[key] = User(
                email=email,
                password_hash=_pswd(),
                full_name=name,
                role=Role.MANAGER.value,
                is_active=active,
                manager_id=users['director'].id,
                display_name=name,
                timezone='Europe/Moscow',
                fixed_salary=salary,
                bonus_per_trial=bonus,
                premium_account=premium,
            )
            db.session.add(users[key])
            db.session.flush()

    # --- TUTORS (6 человек, разные комбинации 5 предметов) ---
    tutors_data = [
        {
            'key': 'tutor', 'email': 'tutor@crm.ru', 'name': 'Ольга Иванова',
            'manager': 'manager', 'phone': '+7 900 000-00-04',
            'telegram': '@tutor_ivanova', 'telegram_id': '100000004',
            'subjects': ['MATH_P', 'MATH_B', 'PHYS'],
            'primary': 'MATH_P', 'hourly_rate': 1200, 'hours': 45,
        },
        {
            'key': 'tutor2', 'email': 'tutor2@crm.ru', 'name': 'Сергей Новиков',
            'manager': 'manager', 'phone': '+7 900 000-00-05',
            'telegram': '@tutor_novikov', 'telegram_id': '100000005',
            'subjects': ['PHYS', 'INF'],
            'primary': 'PHYS', 'hourly_rate': 1100, 'hours': 38,
        },
        {
            'key': 'tutor3', 'email': 'tutor3@crm.ru', 'name': 'Елена Соколова',
            'manager': 'manager2', 'phone': '+7 900 000-00-06',
            'telegram': '@tutor_sokolova',
            'subjects': ['MATH_P'],
            'primary': 'MATH_P', 'hourly_rate': 1400, 'hours': 52,
        },
        {
            'key': 'tutor4', 'email': 'tutor4@crm.ru', 'name': 'Павел Захаров',
            'manager': 'manager2', 'phone': '+7 900 000-00-31',
            'subjects': ['RUS'],
            'primary': 'RUS', 'hourly_rate': 950, 'hours': 20,
            'is_active': False,
        },
        {
            'key': 'tutor5', 'email': 'tutor5@crm.ru', 'name': 'Наталья Белова',
            'manager': 'manager', 'phone': '+7 900 000-00-40',
            'telegram': '@tutor_belova', 'telegram_id': '100000040',
            'subjects': ['MATH_P', 'MATH_B', 'INF'],
            'primary': 'MATH_P', 'hourly_rate': 1300, 'hours': 28,
        },
        {
            'key': 'tutor6', 'email': 'tutor6@crm.ru', 'name': 'Михаил Орлов',
            'manager': 'manager2', 'phone': '+7 900 000-00-41',
            'subjects': ['RUS', 'INF'],
            'primary': 'RUS', 'hourly_rate': 1000, 'hours': 14,
        },
    ]

    for t in tutors_data:
        users[t['key']] = User.query.filter_by(email=t['email']).first()
        if not users[t['key']]:
            users[t['key']] = User(
                email=t['email'],
                password_hash=_pswd(),
                full_name=t['name'],
                role=Role.TUTOR.value,
                is_active=t.get('is_active', True),
                manager_id=users[t['manager']].id,
                display_name=t['name'],
                timezone='Europe/Moscow',
                phone=t['phone'],
                telegram=t.get('telegram'),
                telegram_id=t.get('telegram_id'),
                hourly_rate=t['hourly_rate'],
                hours=t['hours'],
            )
            db.session.add(users[t['key']])
            db.session.flush()

    # --- HR ---
    users['hr'] = User.query.filter_by(email='hr@crm.ru').first()
    if not users['hr']:
        users['hr'] = User(
            email='hr@crm.ru',
            password_hash=_pswd(),
            full_name='Наталья Ким',
            role=Role.HR.value,
            is_active=True,
            manager_id=users['director'].id,
            phone='+7 900 000-00-07',
            hr_fixed_salary=15000,
            hr_bonus_per_task=300,
        )
        db.session.add(users['hr'])
        db.session.flush()

    # --- PARENTS ---
    users['parent'] = User.query.filter_by(email='parent@crm.ru').first()
    if not users['parent']:
        users['parent'] = User(
            email='parent@crm.ru',
            password_hash=_pswd(),
            full_name='Ирина Кузнецова',
            role=Role.PARENT.value,
            is_active=True,
            manager_id=users['manager'].id,
            phone='+7 900 000-00-08',
            telegram='@parent_kuznetsova',
        )
        db.session.add(users['parent'])
        db.session.flush()

    users['parent2'] = User.query.filter_by(email='parent2@crm.ru').first()
    if not users['parent2']:
        users['parent2'] = User(
            email='parent2@crm.ru',
            password_hash=_pswd(),
            full_name='Светлана Павлова',
            role=Role.PARENT.value,
            is_active=True,
            manager_id=users['manager2'].id,
            phone='+7 900 000-00-11',
        )
        db.session.add(users['parent2'])
        db.session.flush()

    # --- GUEST ---
    users['guest'] = User.query.filter_by(email='guest@crm.ru').first()
    if not users['guest']:
        users['guest'] = User(
            email='guest@crm.ru',
            password_hash=_pswd(),
            full_name='Гость Пробного',
            role=Role.GUEST.value,
            is_active=True,
        )
        db.session.add(users['guest'])
        db.session.flush()

    # --- STUDENT USERS ---
    for key, email, name, manager, grade, phone_parent in [
        ('student_user',  'student@crm.ru',  'Артем Кузнецов', 'manager',  9,  '+7 900 000-00-08'),
        ('student_user2', 'student2@crm.ru', 'Мария Павлова',  'manager2', 11, '+7 900 000-00-11'),
        ('student_user3', 'student3@crm.ru', 'Иван Сидоров',   'manager',  10, None),
        ('student_user4', 'student4@crm.ru', 'Дарья Волкова',  'manager',  8,  None),
        ('student_user5', 'student5@crm.ru', 'Николай Орлов',  'manager2', 11, None),
    ]:
        users[key] = User.query.filter_by(email=email).first()
        if not users[key]:
            users[key] = User(
                email=email,
                password_hash=_pswd(),
                full_name=name,
                role=Role.STUDENT.value,
                is_active=True,
                manager_id=users[manager].id,
                display_name=name.split()[0],
                timezone='Europe/Moscow',
                grade=grade,
                parent_phone=phone_parent,
            )
            db.session.add(users[key])
            db.session.flush()

    db.session.flush()
    print(f"  👥 Пользователей: {User.query.count()}")
    return users


# ============================================================
# SUBJECTS (только 5)
# ============================================================

def _create_subjects():
    subjects_data = [
        {'code': 'MATH_P', 'full_name': 'Математика (профиль)', 'abbreviation': 'Мат.проф', 'color_hex': '#4A6CF7'},
        {'code': 'MATH_B', 'full_name': 'Математика (база)',    'abbreviation': 'Мат.база', 'color_hex': '#14B8A6'},
        {'code': 'PHYS',   'full_name': 'Физика',               'abbreviation': 'Физ',      'color_hex': '#7C3AED'},
        {'code': 'RUS',    'full_name': 'Русский язык',         'abbreviation': 'Рус',      'color_hex': '#EF4444'},
        {'code': 'INF',    'full_name': 'Информатика',          'abbreviation': 'Инф',      'color_hex': '#10B981'},
    ]
    subjects = {}
    for data in subjects_data:
        s = SubjectCatalog.query.filter_by(code=data['code']).first()
        if not s:
            s = SubjectCatalog(**data)
            db.session.add(s)
            db.session.flush()
        subjects[data['code']] = s
    print(f"  ✅ Предметов: {len(subjects)}")
    return subjects


# ============================================================
# TUTOR SUBJECTS (несколько предметов у одного репетитора)
# ============================================================

def _create_tutor_subjects(users, subjects):
    """Связи репетитор ↔ предмет. У каждого — 1–3 предмета из 5."""
    tutors_map = {
        'tutor':  {'subjects': ['MATH_P', 'MATH_B', 'PHYS'], 'primary': 'MATH_P', 'rate': 1200},
        'tutor2': {'subjects': ['PHYS', 'INF'],              'primary': 'PHYS',   'rate': 1100},
        'tutor3': {'subjects': ['MATH_P'],                   'primary': 'MATH_P', 'rate': 1400},
        'tutor4': {'subjects': ['RUS'],                      'primary': 'RUS',    'rate': 950},
        'tutor5': {'subjects': ['MATH_P', 'MATH_B', 'INF'],  'primary': 'MATH_P', 'rate': 1300},
        'tutor6': {'subjects': ['RUS', 'INF'],               'primary': 'RUS',    'rate': 1000},
    }

    for key, cfg in tutors_map.items():
        tutor = users[key]
        for code in cfg['subjects']:
            subject = subjects[code]
            existing = TutorSubject.query.filter_by(
                tutor_id=tutor.id, subject_id=subject.id
            ).first()
            if not existing:
                db.session.add(TutorSubject(
                    tutor_id=tutor.id,
                    subject_id=subject.id,
                    is_primary=(code == cfg['primary']),
                    hourly_rate=cfg['rate'],
                    is_active=True,
                ))

        db.session.flush()
        tutor.subject = tutor.primary_subject_name

    db.session.flush()
    print(f"  ✅ TutorSubject: {TutorSubject.query.count()}")


# ============================================================
# RATE CARDS
# ============================================================

def _create_rate_cards(users, subjects):
    cards_by_tutor = {
        'tutor': [
            {'work_type': WorkType.EGE.value, 'subject_id': subjects['MATH_P'].id, 'rate': 1200, 'position': 1},
            {'work_type': WorkType.EGE.value, 'subject_id': subjects['MATH_B'].id, 'rate': 1100, 'position': 2},
            {'work_type': WorkType.EGE.value, 'subject_id': subjects['PHYS'].id,   'rate': 1300, 'position': 3},
            {'work_type': WorkType.OGE.value, 'subject_id': subjects['MATH_P'].id, 'rate': 1000, 'position': 4},
            {'work_type': 'ANY', 'subject_id': None, 'rate': 800, 'position': 5},
        ],
        'tutor2': [
            {'work_type': WorkType.EGE.value, 'subject_id': subjects['PHYS'].id, 'rate': 1100, 'position': 1},
            {'work_type': WorkType.EGE.value, 'subject_id': subjects['INF'].id,  'rate': 1200, 'position': 2},
            {'work_type': WorkType.OGE.value, 'subject_id': subjects['PHYS'].id, 'rate': 900,  'position': 3},
            {'work_type': 'ANY', 'subject_id': None, 'rate': 700, 'position': 4},
        ],
        'tutor3': [
            {'work_type': WorkType.EGE.value, 'subject_id': subjects['MATH_P'].id, 'rate': 1400, 'position': 1},
            {'work_type': WorkType.OGE.value, 'subject_id': subjects['MATH_P'].id, 'rate': 1300, 'position': 2},
        ],
        'tutor4': [
            {'work_type': WorkType.EGE.value, 'subject_id': subjects['RUS'].id, 'rate': 950, 'position': 1},
            {'work_type': WorkType.OGE.value, 'subject_id': subjects['RUS'].id, 'rate': 850, 'position': 2},
        ],
        'tutor5': [
            {'work_type': WorkType.EGE.value, 'subject_id': subjects['MATH_P'].id, 'rate': 1300, 'position': 1},
            {'work_type': WorkType.EGE.value, 'subject_id': subjects['MATH_B'].id, 'rate': 1200, 'position': 2},
            {'work_type': WorkType.EGE.value, 'subject_id': subjects['INF'].id,   'rate': 1400, 'position': 3},
            {'work_type': 'ANY', 'subject_id': None, 'rate': 900, 'position': 4},
        ],
        'tutor6': [
            {'work_type': WorkType.EGE.value, 'subject_id': subjects['RUS'].id, 'rate': 1000, 'position': 1},
            {'work_type': WorkType.EGE.value, 'subject_id': subjects['INF'].id, 'rate': 1150, 'position': 2},
            {'work_type': 'ANY', 'subject_id': None, 'rate': 800, 'position': 3},
        ],
    }

    for tutor_key, cards in cards_by_tutor.items():
        tutor = users[tutor_key]
        for card_data in cards:
            existing = RateCard.query.filter_by(
                tutor_id=tutor.id,
                work_type=card_data['work_type'],
                subject_id=card_data['subject_id']
            ).first()
            if not existing:
                RateCard(tutor_id=tutor.id, **card_data)

    db.session.flush()
    print(f"  ✅ RateCard: {RateCard.query.count()}")


# ============================================================
# TUTOR WALLETS
# ============================================================

def _create_tutor_wallets(users):
    balances = {
        'tutor':  {'frozen': 1800,  'available': 5400,  'withdrawn': 12000},
        'tutor2': {'frozen': 0,     'available': 2000,  'withdrawn': 5000},
        'tutor3': {'frozen': 2800,  'available': 0,     'withdrawn': 0},
        'tutor4': {'frozen': 0,     'available': 0,     'withdrawn': 0},
        'tutor5': {'frozen': 1300,  'available': 3900,  'withdrawn': 0},
        'tutor6': {'frozen': 1250,  'available': 0,     'withdrawn': 2500},
    }
    for key, bal in balances.items():
        wallet = BalanceService.create_tutor_wallet(users[key].id)
        wallet.frozen_balance = bal['frozen']
        wallet.available_balance = bal['available']
        wallet.total_withdrawn = bal['withdrawn']
    db.session.flush()
    print(f"  ✅ TutorWallet: {TutorWallet.query.count()}")


# ============================================================
# STUDENTS
# ============================================================

def _create_students(users):
    students = {}

    # s1 — Артём: ACTIVE
    s1 = Student.query.filter_by(email='student@crm.ru').first()
    if not s1:
        s1 = Student(
            full_name='Артем Кузнецов',
            email='student@crm.ru',
            phone='+7 900 000-00-09',
            messenger=Messenger.TELEGRAM.value,
            messenger_id='@artem_kuznetsov',
            manager_id=users['manager'].id,
            source='LEAD',
            status=StudentStatus.ACTIVE.value,
            parent_name='Ирина Кузнецова',
            parent_phone='+7 900 000-00-08',
            parent_messenger=Messenger.TELEGRAM.value,
            who_pays='parent',
            grade=9,
            activated_at=_dt(days=-30),
        )
        s1.generate_family_code(ttl_days=14)
        db.session.add(s1); db.session.flush()
    students['s1'] = s1

    # s2 — Мария: ACTIVE
    s2 = Student.query.filter_by(email='student2@crm.ru').first()
    if not s2:
        s2 = Student(
            full_name='Мария Павлова',
            email='student2@crm.ru',
            phone='+7 900 000-00-10',
            messenger=Messenger.TELEGRAM.value,
            manager_id=users['manager2'].id,
            source='LEAD',
            status=StudentStatus.ACTIVE.value,
            parent_name='Светлана Павлова',
            parent_phone='+7 900 000-00-11',
            parent_messenger=Messenger.TELEGRAM.value,
            who_pays='parent',
            grade=11,
            activated_at=_dt(days=-15),
        )
        s2.generate_family_code(ttl_days=14)
        db.session.add(s2); db.session.flush()
    students['s2'] = s2

    # s3 — Иван: NEW
    s3 = Student.query.filter_by(email='student3@crm.ru').first()
    if not s3:
        s3 = Student(
            full_name='Иван Сидоров',
            email='student3@crm.ru',
            phone='+7 900 000-00-12',
            messenger=Messenger.MAX.value,
            manager_id=users['manager'].id,
            source='LEAD',
            status=StudentStatus.NEW.value,
            parent_name='Ольга Сидорова',
            parent_phone='+7 900 000-00-13',
            parent_messenger=Messenger.MAX.value,
            who_pays='parent',
            grade=10,
        )
        s3.generate_family_code(ttl_days=14)
        db.session.add(s3); db.session.flush()
    students['s3'] = s3

    # s4 — Дарья: PAUSED
    s4 = Student.query.filter_by(email='student4@crm.ru').first()
    if not s4:
        s4 = Student(
            full_name='Дарья Волкова',
            email='student4@crm.ru',
            phone='+7 900 000-00-32',
            messenger=Messenger.TELEGRAM.value,
            manager_id=users['manager'].id,
            source='LEAD',
            status=StudentStatus.PAUSED.value,
            parent_name='Елена Волкова',
            parent_phone='+7 900 000-00-33',
            parent_messenger=Messenger.TELEGRAM.value,
            who_pays='parent',
            grade=8,
            activated_at=_dt(days=-60),
            paused_at=_dt(days=-7),
            paused_by_id=users['manager'].id,
            no_lesson_days=7,
        )
        s4.generate_family_code(ttl_days=14)
        db.session.add(s4); db.session.flush()
    students['s4'] = s4

    # s5 — Николай: ARCHIVED
    s5 = Student.query.filter_by(email='student5@crm.ru').first()
    if not s5:
        s5 = Student(
            full_name='Николай Орлов',
            email='student5@crm.ru',
            phone='+7 900 000-00-34',
            messenger=Messenger.OTHER.value,
            manager_id=users['manager2'].id,
            source='LEAD',
            status=StudentStatus.ARCHIVED.value,
            parent_name='Татьяна Орлова',
            parent_phone='+7 900 000-00-35',
            parent_messenger=Messenger.OTHER.value,
            who_pays='parent',
            grade=11,
            activated_at=_dt(days=-120),
            archived_at=_dt(days=-30),
        )
        s5.generate_family_code(ttl_days=14)
        db.session.add(s5); db.session.flush()
    students['s5'] = s5

    # s6 — Ксения: ACTIVE (физика + информатика)
    s6 = Student.query.filter_by(email='student6@crm.ru').first()
    if not s6:
        s6 = Student(
            full_name='Ксения Лебедева',
            email='student6@crm.ru',
            phone='+7 900 000-00-50',
            messenger=Messenger.TELEGRAM.value,
            manager_id=users['manager'].id,
            source='LEAD',
            status=StudentStatus.ACTIVE.value,
            parent_name='Марина Лебедева',
            parent_phone='+7 900 000-00-51',
            parent_messenger=Messenger.TELEGRAM.value,
            who_pays='parent',
            grade=11,
            activated_at=_dt(days=-10),
        )
        s6.generate_family_code(ttl_days=14)
        db.session.add(s6); db.session.flush()
    students['s6'] = s6

    # s7 — Егор: ACTIVE (три предмета у tutor5)
    s7 = Student.query.filter_by(email='student7@crm.ru').first()
    if not s7:
        s7 = Student(
            full_name='Егор Соловьёв',
            email='student7@crm.ru',
            phone='+7 900 000-00-60',
            messenger=Messenger.TELEGRAM.value,
            manager_id=users['manager'].id,
            source='LEAD',
            status=StudentStatus.ACTIVE.value,
            parent_name='Оксана Соловьёва',
            parent_phone='+7 900 000-00-61',
            parent_messenger=Messenger.TELEGRAM.value,
            who_pays='parent',
            grade=10,
            activated_at=_dt(days=-5),
        )
        s7.generate_family_code(ttl_days=14)
        db.session.add(s7); db.session.flush()
    students['s7'] = s7

    # s8 — Алиса: ACTIVE (русский + информатика)
    s8 = Student.query.filter_by(email='student8@crm.ru').first()
    if not s8:
        s8 = Student(
            full_name='Алиса Громова',
            email='student8@crm.ru',
            phone='+7 900 000-00-70',
            messenger=Messenger.TELEGRAM.value,
            manager_id=users['manager2'].id,
            source='LEAD',
            status=StudentStatus.ACTIVE.value,
            parent_name='Наталья Громова',
            parent_phone='+7 900 000-00-71',
            parent_messenger=Messenger.TELEGRAM.value,
            who_pays='parent',
            grade=11,
            activated_at=_dt(days=-3),
        )
        s8.generate_family_code(ttl_days=14)
        db.session.add(s8); db.session.flush()
    students['s8'] = s8

    # Связываем User ↔ Student
    users['parent'].student_id = s1.id
    users['student_user'].student_id = s1.id
    users['parent2'].student_id = s2.id
    users['student_user2'].student_id = s2.id
    users['student_user3'].student_id = s3.id
    users['student_user4'].student_id = s4.id
    users['student_user5'].student_id = s5.id
    db.session.flush()

    print(f"  ✅ Учеников: {Student.query.count()}")
    return students


# ============================================================
# CLIENT WALLETS
# ============================================================

def _create_client_wallets(students):
    balances = {
        's1': Decimal('5000.00'),
        's2': Decimal('2800.00'),
        's3': Decimal('0.00'),
        's4': Decimal('1500.00'),
        's5': Decimal('-500.00'),
        's6': Decimal('1200.00'),
        's7': Decimal('3500.00'),
        's8': Decimal('800.00'),
    }
    for key, balance in balances.items():
        wallet = BalanceService.create_client_wallet(students[key].id)
        wallet.balance = balance
    db.session.flush()
    print(f"  ✅ ClientWallet: {ClientWallet.query.count()}")


# ============================================================
# STUDENT SUBJECTS
# ============================================================

def _create_student_subjects(users, students, subjects):
    data = [
        # Артём — Мат.проф + Русский
        {'s': 's1', 'subj': 'MATH_P', 'tutor': 'tutor',  'wt': WorkType.EGE.value, 'cp': 2500, 'tr': 1200},
        {'s': 's1', 'subj': 'RUS',    'tutor': 'tutor4', 'wt': WorkType.EGE.value, 'cp': 2000, 'tr': 950},

        # Мария — Мат.проф + Информатика
        {'s': 's2', 'subj': 'MATH_P', 'tutor': 'tutor3', 'wt': WorkType.EGE.value, 'cp': 2800, 'tr': 1400},
        {'s': 's2', 'subj': 'INF',    'tutor': 'tutor2', 'wt': WorkType.OGE.value, 'cp': 2200, 'tr': 900},

        # Иван — Мат.база
        {'s': 's3', 'subj': 'MATH_B', 'tutor': 'tutor',  'wt': WorkType.OGE.value, 'cp': 2200, 'tr': 900},

        # Дарья — Мат.проф (PAUSED)
        {'s': 's4', 'subj': 'MATH_P', 'tutor': 'tutor3', 'wt': WorkType.OGE.value, 'cp': 2400, 'tr': 1300},

        # Николай — Физика (ARCHIVED)
        {'s': 's5', 'subj': 'PHYS',   'tutor': 'tutor2', 'wt': WorkType.EGE.value, 'cp': 2000, 'tr': 1000},

        # Ксения — Физика + Информатика
        {'s': 's6', 'subj': 'PHYS',   'tutor': 'tutor2', 'wt': WorkType.EGE.value, 'cp': 2300, 'tr': 1100},
        {'s': 's6', 'subj': 'INF',    'tutor': 'tutor2', 'wt': WorkType.EGE.value, 'cp': 2400, 'tr': 1200},

        # Егор — Мат.проф + Мат.база + Информатика
        {'s': 's7', 'subj': 'MATH_P', 'tutor': 'tutor5', 'wt': WorkType.EGE.value, 'cp': 2700, 'tr': 1300},
        {'s': 's7', 'subj': 'MATH_B', 'tutor': 'tutor5', 'wt': WorkType.EGE.value, 'cp': 2500, 'tr': 1200},
        {'s': 's7', 'subj': 'INF',    'tutor': 'tutor5', 'wt': WorkType.EGE.value, 'cp': 2800, 'tr': 1400},

        # Алиса — Русский + Информатика
        {'s': 's8', 'subj': 'RUS',    'tutor': 'tutor6', 'wt': WorkType.EGE.value, 'cp': 2400, 'tr': 1000},
        {'s': 's8', 'subj': 'INF',    'tutor': 'tutor6', 'wt': WorkType.EGE.value, 'cp': 2600, 'tr': 1150},
    ]

    ss_map = {}
    for row in data:
        student = students[row['s']]
        subject = subjects[row['subj']]
        existing = StudentSubject.query.filter_by(
            student_id=student.id,
            subject_id=subject.id
        ).first()
        if not existing:
            ss = StudentSubject(
                student_id=student.id,
                subject_id=subject.id,
                tutor_id=users[row['tutor']].id,
                work_type=row['wt'],
                client_price=row['cp'],
                tutor_rate_snapshot=row['tr'],
                spread=row['cp'] - row['tr'],
                is_active=True,
            )
            db.session.add(ss); db.session.flush()
        else:
            ss = existing
        ss_map[(row['s'], row['subj'])] = ss

    print(f"  ✅ StudentSubject: {StudentSubject.query.count()}")
    return ss_map


# ============================================================
# LEADS
# ============================================================

def _create_leads(users, subjects):
    leads_data = [
        {'name': 'Петр Козлов',        'mgr': 'manager',  'tut': 'tutor',  'subj': 'MATH_P',
         'wt': WorkType.EGE.value, 'tariff': LeadTariff.COMMISSION.value, 'cost': 1800,
         'cp': 2500, 'tr': 1200, 'spread': 1300,
         'td': _dt(days=-7), 'ts': LeadStatus.TRIAL_CONDUCTED.value,
         'outcome': LeadOutcome.AGREED.value, 'agreed_at': _dt(days=-6),
         'fixed': True, 'fixed_at': _dt(days=-5)},

        {'name': 'Алексей Морозов',    'mgr': 'manager',  'tut': 'tutor2', 'subj': 'PHYS',
         'wt': WorkType.OGE.value, 'tariff': LeadTariff.RESPONSE.value, 'cost': None,
         'cp': 2000, 'tr': 900, 'spread': 1100,
         'td': _dt(days=-3), 'ts': LeadStatus.TRIAL_CONDUCTED.value,
         'outcome': LeadOutcome.REFUSED.value, 'fixed': False},

        {'name': 'София Белова',       'mgr': 'manager2', 'tut': 'tutor3', 'subj': 'MATH_P',
         'wt': WorkType.EGE.value, 'tariff': LeadTariff.RESPONSE.value, 'cost': None,
         'cp': 3000, 'tr': 1400, 'spread': 1600,
         'td': _dt(days=2), 'ts': LeadStatus.TRIAL_SCHEDULED.value,
         'outcome': LeadOutcome.PENDING.value, 'fixed': False},

        {'name': 'Дмитрий Егоров',     'mgr': 'manager',  'tut': 'tutor4', 'subj': 'RUS',
         'wt': WorkType.OGE.value, 'tariff': LeadTariff.COMMISSION.value, 'cost': 1500,
         'cp': 2200, 'tr': 1000, 'spread': 1200,
         'td': _dt(days=-1), 'ts': LeadStatus.TRIAL_NOT_CONDUCTED.value,
         'outcome': LeadOutcome.PENDING.value, 'fixed': False},

        {'name': 'Гость Пробного',     'mgr': 'manager',  'tut': 'tutor',  'subj': 'MATH_P',
         'wt': WorkType.EGE.value, 'tariff': LeadTariff.RESPONSE.value, 'cost': None,
         'cp': 2500, 'tr': 1200, 'spread': 1300,
         'td': _dt(days=1), 'ts': LeadStatus.TRIAL_SCHEDULED.value,
         'outcome': LeadOutcome.PENDING.value, 'fixed': False},

        {'name': 'Клиент из-под репетитора', 'mgr': 'manager2', 'tut': 'tutor3', 'subj': 'MATH_P',
         'wt': WorkType.EGE.value, 'tariff': LeadTariff.RESPONSE.value, 'cost': None,
         'cp': 2600, 'tr': 1400, 'spread': 1200,
         'td': _dt(days=3), 'ts': LeadStatus.TRIAL_SCHEDULED.value,
         'outcome': LeadOutcome.PENDING.value, 'fixed': False,
         'mode': 'FROM_TUTOR_NAME', 'tutor_display_name': 'Елена Соколова'},

        {'name': 'Отменённая заявка', 'mgr': 'manager', 'tut': 'tutor', 'subj': 'MATH_P',
         'wt': WorkType.EGE.value, 'tariff': LeadTariff.RESPONSE.value, 'cost': None,
         'cp': 2500, 'tr': 1200, 'spread': 1300,
         'td': _dt(days=-14), 'ts': LeadStatus.TRIAL_CONDUCTED.value,
         'outcome': LeadOutcome.AGREED.value, 'agreed_at': _dt(days=-13),
         'fixed': False,
         'unfix_reason': 'Клиент передумал, попросил вернуть в работу',
         'unfix_requested_at': _dt(days=-12)},

        # Дополнительные заявки
        {'name': 'Ольга Тихонова',    'mgr': 'manager',  'tut': 'tutor5', 'subj': 'INF',
         'wt': WorkType.EGE.value, 'tariff': LeadTariff.RESPONSE.value, 'cost': None,
         'cp': 2700, 'tr': 1400, 'spread': 1300,
         'td': _dt(days=5), 'ts': LeadStatus.TRIAL_SCHEDULED.value,
         'outcome': LeadOutcome.PENDING.value, 'fixed': False},

        {'name': 'Роман Кузьмин',     'mgr': 'manager2', 'tut': 'tutor6', 'subj': 'RUS',
         'wt': WorkType.EGE.value, 'tariff': LeadTariff.COMMISSION.value, 'cost': 2000,
         'cp': 3000, 'tr': 1000, 'spread': 2000,
         'td': _dt(days=1), 'ts': LeadStatus.TRIAL_SCHEDULED.value,
         'outcome': LeadOutcome.PENDING.value, 'fixed': True, 'fixed_at': _dt(days=-1)},

        {'name': 'Виктория Панина',   'mgr': 'manager',  'tut': 'tutor2', 'subj': 'INF',
         'wt': WorkType.EGE.value, 'tariff': LeadTariff.RESPONSE.value, 'cost': None,
         'cp': 2500, 'tr': 1200, 'spread': 1300,
         'td': _dt(days=-5), 'ts': LeadStatus.TRIAL_CONDUCTED.value,
         'outcome': LeadOutcome.AGREED.value, 'agreed_at': _dt(days=-4),
         'fixed': True, 'fixed_at': _dt(days=-4)},

        {'name': 'Артур Гаспарян',    'mgr': 'manager',  'tut': 'tutor5', 'subj': 'MATH_B',
         'wt': WorkType.OGE.value, 'tariff': LeadTariff.RESPONSE.value, 'cost': None,
         'cp': 2300, 'tr': 1200, 'spread': 1100,
         'td': _dt(days=-2), 'ts': LeadStatus.TRIAL_CONDUCTED.value,
         'outcome': LeadOutcome.AGREED.value, 'agreed_at': _dt(days=-1),
         'fixed': True, 'fixed_at': _dt(days=-1)},
    ]

    leads = []
    for row in leads_data:
        lead = Lead.query.filter_by(student_name=row['name']).first()
        if not lead:
            lead = Lead(
                manager_id=users[row['mgr']].id,
                tutor_id=users[row['tut']].id,
                subject_id=subjects[row['subj']].id,
                student_name=row['name'],
                student_phone='+7 900 000-01-00',
                student_messenger=Messenger.TELEGRAM.value,
                parent_name='Родитель ' + row['name'].split()[0],
                parent_phone='+7 900 000-01-01',
                parent_messenger=Messenger.TELEGRAM.value,
                who_pays='parent',
                work_type=row['wt'],
                tariff=row['tariff'],
                tariff_cost=row['cost'],
                client_price=row['cp'],
                tutor_rate_snapshot=row['tr'],
                spread=row['spread'],
                trial_date=row['td'],
                trial_status=row['ts'],
                outcome=row['outcome'],
                agreed_at=row.get('agreed_at'),
                is_fixed=row['fixed'],
                fixed_at=row.get('fixed_at'),
                fixed_by=users[row['mgr']].id if row['fixed'] else None,
                mode=row.get('mode', 'FROM_IP'),
                tutor_display_name=row.get('tutor_display_name'),
                unfix_reason=row.get('unfix_reason'),
                unfix_requested_at=row.get('unfix_requested_at'),
            )
            db.session.add(lead); db.session.flush()
        leads.append(lead)

    print(f"  ✅ Lead: {Lead.query.count()}")
    return leads


# ============================================================
# LESSONS
# ============================================================

def _create_lessons(users, students, ss_map, leads):
    lessons = []

    def _add(student_key, subj_code, tutor_key, days, hours, dur, outcome=None,
             is_paid=False, paid_at=None, earned=0, payout=PayoutStatus.PENDING.value,
             comment=None, is_rolled_back=False, rollback_reason=None,
             is_trial=False, lead=None, guest_code=None, is_offer_signed=False):
        ss = ss_map.get((student_key, subj_code)) if student_key else None
        l = Lesson(
            student_id=students[student_key].id if student_key else None,
            student_subject_id=ss.id if ss else None,
            tutor_id=users[tutor_key].id,
            lead_id=lead.id if lead else None,
            scheduled_at=_dt(days=days, hours=hours),
            duration_hours=Decimal(str(dur)),
            outcome=outcome,
            comment=comment,
            is_paid=is_paid,
            paid_at=paid_at,
            tutor_earned_rub=earned,
            payout_status=payout,
            is_rolled_back=is_rolled_back,
            rollback_reason=rollback_reason,
            is_trial=is_trial,
            guest_code=guest_code,
            is_offer_signed=is_offer_signed,
        )
        db.session.add(l); lessons.append(l)
        return l

    # --- Артём: 5 уроков ---
    _add('s1', 'MATH_P', 'tutor', -3, -2, 1.5, LessonOutcome.CONDUCTED.value,
         is_paid=True, paid_at=_dt(days=-2), earned=1800,
         payout=PayoutStatus.FROZEN.value, comment='Разобрали тригонометрию')
    _add('s1', 'MATH_P', 'tutor', -1, -3, 1.0, LessonOutcome.CONDUCTED.value)
    _add('s1', 'MATH_P', 'tutor', -7, -3, 2.0, LessonOutcome.CANCELLED.value,
         comment='Отмена (болезнь)')
    _add('s1', 'MATH_P', 'tutor', 2, 10, 1.0)
    _add('s1', 'RUS',    'tutor4', 4, 15, 1.0)

    # --- Мария: 4 урока ---
    _add('s2', 'MATH_P', 'tutor3', -10, -3, 2.0, LessonOutcome.CONDUCTED.value,
         is_paid=True, paid_at=_dt(days=-9), earned=2800,
         payout=PayoutStatus.AVAILABLE.value)
    _add('s2', 'MATH_P', 'tutor3', -1, -3, 2.0, LessonOutcome.CONDUCTED.value,
         is_paid=True, paid_at=_dt(hours=-12), earned=2800,
         payout=PayoutStatus.FROZEN.value)
    _add('s2', 'MATH_P', 'tutor3', 1, 12, 1.0)
    _add('s2', 'INF',    'tutor2', -5, -5, 1.5, LessonOutcome.CONDUCTED.value,
         is_paid=True, paid_at=_dt(days=-4), earned=1350,
         payout=PayoutStatus.FROZEN.value)

    # --- Иван: 2 урока (включая ROLLBACK) ---
    _add('s3', 'MATH_B', 'tutor', -2, -4, 1.0, LessonOutcome.CONDUCTED.value)
    _add('s3', 'MATH_B', 'tutor', -8, -3, 1.0,
         is_rolled_back=True,
         rollback_reason='Ошибочно закрыт, ученик не пришёл')

    # --- Дарья (PAUSED): 1 урок ---
    _add('s4', 'MATH_P', 'tutor3', -7, -2, 1.5, LessonOutcome.CONDUCTED.value,
         is_paid=True, paid_at=_dt(days=-6), earned=1950,
         payout=PayoutStatus.AVAILABLE.value)

    # --- Ксения: 2 урока ---
    _add('s6', 'PHYS', 'tutor2', -4, -3, 1.5, LessonOutcome.CONDUCTED.value,
         is_paid=True, paid_at=_dt(days=-3), earned=1650,
         payout=PayoutStatus.FROZEN.value)
    _add('s6', 'INF',  'tutor2', 3, 14, 1.0)

    # --- Егор: 3 урока ---
    _add('s7', 'MATH_P', 'tutor5', -2, -3, 1.5, LessonOutcome.CONDUCTED.value,
         is_paid=True, paid_at=_dt(days=-1), earned=1950,
         payout=PayoutStatus.FROZEN.value)
    _add('s7', 'MATH_B', 'tutor5', -1, -5, 1.0, LessonOutcome.CONDUCTED.value)
    _add('s7', 'INF',    'tutor5', 2, 16, 1.0)

    # --- Алиса: 2 урока ---
    _add('s8', 'RUS', 'tutor6', -3, -2, 1.5, LessonOutcome.CONDUCTED.value,
         is_paid=True, paid_at=_dt(days=-2), earned=1500,
         payout=PayoutStatus.FROZEN.value)
    _add('s8', 'INF', 'tutor6', 4, 15, 1.0)

    # --- Пробный урок гостя ---
    guest_lead = Lead.query.filter_by(student_name='Гость Пробного').first()
    if guest_lead and Lesson.query.filter_by(lead_id=guest_lead.id, is_trial=True).count() == 0:
        _add(None, None, 'tutor', 1, 11, 1.0,
             is_trial=True, lead=guest_lead,
             guest_code=Lesson.generate_guest_code())

    # --- Пробный урок с подписанной офертой ---
    trial_lead2 = Lead.query.filter_by(student_name='Клиент из-под репетитора').first()
    if trial_lead2 and Lesson.query.filter_by(lead_id=trial_lead2.id, is_trial=True).count() == 0:
        _add(None, None, 'tutor3', 3, 15, 1.0,
             is_trial=True, lead=trial_lead2,
             guest_code=Lesson.generate_guest_code(),
             is_offer_signed=True)

    db.session.flush()
    print(f"  ✅ Lesson: {Lesson.query.count()}")
    return lessons


# ============================================================
# TOCHKA TRANSACTIONS
# ============================================================

def _create_tochka_transactions(students):
    data = [
        {'s': 's1', 'amount': Decimal('5000.00'), 'status': TochkaPaymentStatus.PAID.value,
         'paid_at': _dt(days=-24), 'expires_at': _dt(days=-25), 'created_at': _dt(days=-25)},
        {'s': 's1', 'amount': Decimal('3000.00'), 'status': TochkaPaymentStatus.PAID.value,
         'paid_at': _dt(days=-10), 'expires_at': _dt(days=-11), 'created_at': _dt(days=-11)},
        {'s': 's2', 'amount': Decimal('2800.00'), 'status': TochkaPaymentStatus.PAID.value,
         'paid_at': _dt(days=-9), 'expires_at': _dt(days=-10), 'created_at': _dt(days=-10)},
        {'s': 's4', 'amount': Decimal('1500.00'), 'status': TochkaPaymentStatus.PAID.value,
         'paid_at': _dt(days=-6), 'expires_at': _dt(days=-7), 'created_at': _dt(days=-7)},
        {'s': 's3', 'amount': Decimal('3000.00'), 'status': TochkaPaymentStatus.PENDING.value,
         'paid_at': None, 'expires_at': _dt(days=2), 'created_at': _dt(days=-1)},
        {'s': 's5', 'amount': Decimal('2000.00'), 'status': TochkaPaymentStatus.EXPIRED.value,
         'paid_at': None, 'expires_at': _dt(days=-5), 'created_at': _dt(days=-8)},
        {'s': 's3', 'amount': Decimal('1000.00'), 'status': TochkaPaymentStatus.FAILED.value,
         'paid_at': None, 'expires_at': _dt(days=-2), 'created_at': _dt(days=-5)},
        {'s': 's6', 'amount': Decimal('1200.00'), 'status': TochkaPaymentStatus.PAID.value,
         'paid_at': _dt(days=-3), 'expires_at': _dt(days=-4), 'created_at': _dt(days=-4)},
        {'s': 's7', 'amount': Decimal('3500.00'), 'status': TochkaPaymentStatus.PAID.value,
         'paid_at': _dt(days=-2), 'expires_at': _dt(days=-3), 'created_at': _dt(days=-3)},
        {'s': 's8', 'amount': Decimal('800.00'), 'status': TochkaPaymentStatus.PAID.value,
         'paid_at': _dt(days=-1), 'expires_at': _dt(days=-2), 'created_at': _dt(days=-2)},
    ]

    for i, row in enumerate(data, start=1):
        pid = f'tochka_demo_{i}'
        existing = TochkaTransaction.query.filter_by(payment_id=pid).first()
        if not existing:
            db.session.add(TochkaTransaction(
                student_id=students[row['s']].id,
                amount=row['amount'],
                operation_type=TochkaOperationType.REPLENISHMENT.value,
                payment_link=f'https://enter.tochka.com/pay/{pid}',
                payment_id=pid,
                status=row['status'],
                expires_at=row['expires_at'],
                paid_at=row.get('paid_at'),
                created_at=row.get('created_at', datetime.utcnow()),
            ))

    db.session.flush()
    print(f"  ✅ TochkaTransaction: {TochkaTransaction.query.count()}")


# ============================================================
# DOCUMENT ACCEPTANCE LOG
# ============================================================

def _create_document_acceptance(students, leads):
    for key in ['s1', 's2', 's4', 's6', 's7', 's8']:
        student = students[key]
        for doc_type in [DocumentType.OFFER.value, DocumentType.IP_RULES.value]:
            existing = DocumentAcceptanceLog.query.filter_by(
                student_id=student.id, document_type=doc_type
            ).first()
            if not existing:
                db.session.add(DocumentAcceptanceLog(
                    student_id=student.id,
                    document_type=doc_type,
                    document_version='1.0',
                    client_name=student.full_name,
                    ip_address='127.0.0.1',
                    user_agent='TestData/1.0',
                    accepted_at=_dt(days=-20),
                ))

    for lead in leads:
        if lead.trial_status == LeadStatus.TRIAL_SCHEDULED.value:
            for doc_type in [DocumentType.OFFER.value, DocumentType.IP_RULES.value]:
                existing = DocumentAcceptanceLog.query.filter_by(
                    lead_id=lead.id, document_type=doc_type
                ).first()
                if not existing:
                    db.session.add(DocumentAcceptanceLog(
                        lead_id=lead.id,
                        guest_identifier=f'guest_{lead.id}',
                        document_type=doc_type,
                        document_version='1.0',
                        client_name=lead.student_name,
                        ip_address='127.0.0.1',
                        user_agent='TestData/1.0',
                        accepted_at=_dt(days=-1),
                    ))

    db.session.flush()
    print(f"  ✅ DocumentAcceptanceLog: {DocumentAcceptanceLog.query.count()}")


# ============================================================
# MANAGER INVITE CODES
# ============================================================

def _create_manager_invite_codes(users, students):
    s1 = students['s1']
    if not ManagerInviteCode.query.filter_by(student_id=s1.id).first():
        code = ManagerInviteCode.generate_code(manager_id=users['manager'].id)
        code.student_id = s1.id
        code.is_used = True
        code.used_at = _dt(days=-29)
        db.session.add(code)

    s2 = students['s2']
    if not ManagerInviteCode.query.filter_by(student_id=s2.id).first():
        code = ManagerInviteCode.generate_code(manager_id=users['manager2'].id)
        code.student_id = s2.id
        code.is_used = True
        code.used_at = _dt(days=-14)
        db.session.add(code)

    if not ManagerInviteCode.query.filter_by(
        manager_id=users['manager'].id, is_used=False
    ).first():
        db.session.add(ManagerInviteCode.generate_code(
            manager_id=users['manager'].id, ttl_days=14
        ))

    if not ManagerInviteCode.query.filter_by(
        manager_id=users['manager2'].id, is_used=False
    ).filter(ManagerInviteCode.expires_at < datetime.utcnow()).first():
        db.session.add(ManagerInviteCode.generate_code(
            manager_id=users['manager2'].id, ttl_days=-1
        ))

    db.session.flush()
    print(f"  ✅ ManagerInviteCode: {ManagerInviteCode.query.count()}")


# ============================================================
# CONSOLE WEEKLY TASKS + BATCHES
# ============================================================

def _create_console_tasks(users):
    week_start = _d(days=-datetime.utcnow().weekday())
    week_end = week_start + timedelta(days=6)
    prev_week_start = week_start - timedelta(days=7)
    prev_week_end = week_start - timedelta(days=1)

    # Текущая неделя — RESERVED
    for key in ['tutor', 'tutor2', 'tutor3', 'tutor5', 'tutor6']:
        if not ConsoleWeeklyTask.query.filter_by(
            tutor_id=users[key].id, week_start=week_start
        ).first():
            db.session.add(ConsoleWeeklyTask(
                tutor_id=users[key].id,
                week_start=week_start,
                week_end=week_end,
                status=ConsoleTaskStatus.RESERVED.value,
                reserve_task_id=f'console_reserve_{key}_{week_start.isoformat()}',
            ))

    # Прошлая неделя
    t1 = ConsoleWeeklyTask.query.filter_by(
        tutor_id=users['tutor'].id, week_start=prev_week_start
    ).first()
    if not t1:
        t1 = ConsoleWeeklyTask(
            tutor_id=users['tutor'].id,
            week_start=prev_week_start, week_end=prev_week_end,
            status=ConsoleTaskStatus.EXPANDED.value,
            reserve_task_id='console_reserve_prev_1',
            additional_task_id='console_extra_prev_1',
            conducted_lessons_count=3,
            total_payout_amount=5400,
        )
        db.session.add(t1)

    t2 = ConsoleWeeklyTask.query.filter_by(
        tutor_id=users['tutor2'].id, week_start=prev_week_start
    ).first()
    if not t2:
        t2 = ConsoleWeeklyTask(
            tutor_id=users['tutor2'].id,
            week_start=prev_week_start, week_end=prev_week_end,
            status=ConsoleTaskStatus.CONFIRMED.value,
            reserve_task_id='console_reserve_prev_2',
            conducted_lessons_count=1,
            total_payout_amount=1100,
        )
        db.session.add(t2)

    t3 = ConsoleWeeklyTask.query.filter_by(
        tutor_id=users['tutor3'].id, week_start=prev_week_start
    ).first()
    if not t3:
        t3 = ConsoleWeeklyTask(
            tutor_id=users['tutor3'].id,
            week_start=prev_week_start, week_end=prev_week_end,
            status=ConsoleTaskStatus.CANCELLED.value,
            reserve_task_id='console_reserve_prev_3',
            conducted_lessons_count=0,
            total_payout_amount=0,
        )
        db.session.add(t3)

    db.session.flush()

    batch = ConsolePayoutBatch.query.filter_by(week_start=prev_week_start).first()
    if not batch:
        batch = ConsolePayoutBatch(
            director_id=users['director'].id,
            week_start=prev_week_start, week_end=prev_week_end,
            total_amount=6500, tutors_count=2,
            status=ConsoleBatchStatus.APPROVED.value,
            console_batch_id=f'console_batch_prev_{prev_week_start.isoformat()}',
            approved_at=_dt(days=-1),
        )
        db.session.add(batch); db.session.flush()
        t1.batch_id = batch.id
        t2.batch_id = batch.id

    if not ConsolePayoutBatch.query.filter_by(week_start=week_start).first():
        db.session.add(ConsolePayoutBatch(
            director_id=users['director'].id,
            week_start=week_start, week_end=week_end,
            total_amount=0, tutors_count=0,
            status=ConsoleBatchStatus.DRAFT.value,
        ))

    db.session.flush()
    print(f"  ✅ ConsoleWeeklyTask: {ConsoleWeeklyTask.query.count()}")
    print(f"  ✅ ConsolePayoutBatch: {ConsolePayoutBatch.query.count()}")


# ============================================================
# AUDIT LOG
# ============================================================

def _create_audit_logs(users, lessons, students):
    if AuditLog.query.count() >= 6:
        return

    director = users['director']
    manager = users['manager']

    if not AuditLog.query.filter_by(action=AuditAction.UNFIX_LEAD.value).first():
        db.session.add(AuditLog(
            user_id=director.id,
            action=AuditAction.UNFIX_LEAD.value,
            entity_type='Lead', entity_id=1,
            old_value='is_fixed=True', new_value='is_fixed=False',
            reason='Клиент передумал, попросил вернуть заявку в работу для повторного пробного',
            created_at=_dt(days=-12),
        ))

    if not AuditLog.query.filter_by(action=AuditAction.ROLLBACK_LESSON.value).first():
        db.session.add(AuditLog(
            user_id=director.id,
            action=AuditAction.ROLLBACK_LESSON.value,
            entity_type='Lesson', entity_id=3,
            old_value='outcome=CONDUCTED', new_value='outcome=None',
            reason='Ошибочно закрытое занятие: ученик не пришёл, репетитор подтвердил неявку',
            created_at=_dt(days=-8),
        ))

    if not AuditLog.query.filter_by(action=AuditAction.RATE_PRICE_CHANGE.value).first():
        db.session.add(AuditLog(
            user_id=director.id,
            action=AuditAction.RATE_PRICE_CHANGE.value,
            entity_type='StudentSubject', entity_id=1,
            old_value='client_price=2400', new_value='client_price=2500',
            reason='Повышение цены клиента по согласованию с родителем с нового месяца обучения',
            created_at=_dt(days=-20),
        ))

    if not AuditLog.query.filter_by(action=AuditAction.STUDENT_STATUS_MANUAL.value).first():
        db.session.add(AuditLog(
            user_id=manager.id,
            action=AuditAction.STUDENT_STATUS_MANUAL.value,
            entity_type='Student', entity_id=students['s4'].id,
            old_value='status=ACTIVE', new_value='status=PAUSED',
            reason='Ученик ушёл на длительный перерыв по семейным обстоятельствам, статус изменён вручную',
            created_at=_dt(days=-7),
        ))

    if not AuditLog.query.filter_by(action=AuditAction.PAYOUT_BATCH_START.value).first():
        db.session.add(AuditLog(
            user_id=director.id,
            action=AuditAction.PAYOUT_BATCH_START.value,
            entity_type='ConsolePayoutBatch', entity_id=1,
            old_value=None, new_value='total=6500, tutors=2',
            reason='Закрытие недели и отправка пачки выплат в Консоль.Про для двух репетиторов',
            created_at=_dt(days=-1),
        ))

    if not AuditLog.query.filter_by(action=AuditAction.EMPLOYEE_REASSIGN.value).first():
        db.session.add(AuditLog(
            user_id=director.id,
            action=AuditAction.EMPLOYEE_REASSIGN.value,
            entity_type='User', entity_id=users['tutor3'].id,
            old_value='manager_id=1', new_value='manager_id=2',
            reason='Перевод репетитора Соколовой в команду менеджера Волкова по решению руководителя',
            created_at=_dt(days=-15),
        ))

    db.session.flush()
    print(f"  ✅ AuditLog: {AuditLog.query.count()}")


# ============================================================
# HOMEWORK
# ============================================================

def _create_homework(users, students, lessons):
    if Homework.query.count() > 0:
        return

    s1 = students['s1']
    tutor = users['tutor']
    lesson_s1 = Lesson.query.filter_by(
        student_id=s1.id, outcome=LessonOutcome.CONDUCTED.value
    ).first()

    if not lesson_s1:
        return

    db.session.add(Homework(
        lesson_id=lesson_s1.id, tutor_id=tutor.id, student_id=s1.id,
        title='Тригонометрия: задачи 1-10',
        description='Решить задачи на основные тригонометрические тождества',
        attachments=[{'name': 'task1.pdf', 'url': '/static/demo/task1.pdf'}],
        status=HomeworkStatus.ISSUED.value,
        deadline=_dt(days=3),
    ))

    db.session.add(Homework(
        lesson_id=lesson_s1.id, tutor_id=tutor.id, student_id=s1.id,
        title='Производные: примеры 1-5',
        description='Найти производные сложных функций',
        status=HomeworkStatus.SUBMITTED.value,
        student_submission='Все 5 примеров решены, смотрите скан',
        student_attachments=[{'name': 'solution.pdf', 'url': '/static/demo/solution.pdf'}],
        submitted_at=_dt(days=-1),
        deadline=_dt(days=1),
    ))

    db.session.add(Homework(
        lesson_id=lesson_s1.id, tutor_id=tutor.id, student_id=s1.id,
        title='Логарифмы: базовые свойства',
        description='Разобрать основные свойства логарифмов',
        status=HomeworkStatus.CHECKED.value,
        student_submission='Готово',
        submitted_at=_dt(days=-5),
        tutor_feedback='Всё верно, но обрати внимание на переход к новому основанию',
        checked_at=_dt(days=-4),
        deadline=_dt(days=-3),
    ))

    db.session.add(Homework(
        lesson_id=lesson_s1.id, tutor_id=tutor.id, student_id=s1.id,
        title='Иррациональные уравнения',
        description='Решить 10 уравнений',
        status=HomeworkStatus.REVISE.value,
        student_submission='Сделал 8 из 10',
        submitted_at=_dt(days=-2),
        tutor_feedback='Задачи 4 и 7 решены неверно, доработай',
        checked_at=_dt(days=-1),
        deadline=_dt(days=2),
    ))

    db.session.flush()
    print(f"  ✅ Homework: {Homework.query.count()}")


# ============================================================
# LESSON LOGS
# ============================================================

def _create_lesson_logs(users, lessons):
    if LessonLog.query.count() > 0:
        return
    if not lessons:
        return

    lesson = lessons[0]
    director = users['director']
    manager = users['manager']

    db.session.add(LessonLog(
        lesson_id=lesson.id, user_id=manager.id, action='CREATE',
        new_value='lesson created',
        reason='Создано менеджером при согласовании расписания',
        created_at=_dt(days=-4),
    ))
    db.session.add(LessonLog(
        lesson_id=lesson.id, user_id=users['tutor'].id, action='CLOSE',
        old_value='outcome=None', new_value='outcome=CONDUCTED',
        reason='Занятие проведено по расписанию',
        comment='Ученик хорошо усвоил материал',
        created_at=_dt(days=-3),
    ))
    db.session.add(LessonLog(
        lesson_id=lesson.id, user_id=director.id, action='MARK_PAID',
        old_value='is_paid=False', new_value='is_paid=True',
        reason='Оплата получена по вебхуку Точка Банка',
        created_at=_dt(days=-2),
    ))

    db.session.flush()
    print(f"  ✅ LessonLog: {LessonLog.query.count()}")


# ============================================================
# SERIES
# ============================================================

def _create_series(students, ss_map):
    data = [
        {'s': 's1', 'subj': 'MATH_P', 'day': 3, 'time': '18:00', 'dur': Decimal('1.5')},
        {'s': 's1', 'subj': 'MATH_P', 'day': 6, 'time': '11:00', 'dur': Decimal('2.0')},
        {'s': 's1', 'subj': 'RUS',    'day': 1, 'time': '19:00', 'dur': Decimal('1.0')},
        {'s': 's2', 'subj': 'MATH_P', 'day': 2, 'time': '16:00', 'dur': Decimal('2.0')},
        {'s': 's2', 'subj': 'INF',    'day': 4, 'time': '17:00', 'dur': Decimal('1.5')},
        {'s': 's7', 'subj': 'MATH_P', 'day': 3, 'time': '15:00', 'dur': Decimal('1.5')},
        {'s': 's7', 'subj': 'INF',    'day': 5, 'time': '16:00', 'dur': Decimal('1.0')},
        {'s': 's8', 'subj': 'RUS',    'day': 2, 'time': '17:00', 'dur': Decimal('1.5')},
    ]
    for row in data:
        ss = ss_map.get((row['s'], row['subj']))
        if not ss:
            continue
        existing = Series.query.filter_by(
            student_subject_id=ss.id, day_of_week=row['day']
        ).first()
        if not existing:
            db.session.add(Series(
                student_subject_id=ss.id,
                day_of_week=row['day'],
                start_time=row['time'],
                duration_hours=row['dur'],
                is_active=True,
            ))
    db.session.flush()
    print(f"  ✅ Series: {Series.query.count()}")


# ============================================================
# TASKS
# ============================================================

def _create_tasks(users):
    tasks_data = [
        {'from': 'director', 'to': 'hr', 'title': 'Проверить резюме',
         'desc': '5 новых резюме репетиторов', 'status': TaskStatus.ISSUED.value,
         'due': _dt(days=3)},
        {'from': 'director', 'to': 'hr', 'title': 'Обновить инструкции',
         'desc': 'Обновить должностные инструкции',
         'status': TaskStatus.SUBMITTED.value, 'due': _dt(days=-1),
         'submitted_at': _dt(hours=-5),
         'report': 'Готово, направлено на согласование'},
        {'from': 'director', 'to': 'hr', 'title': 'Настроить онбординг',
         'desc': 'Разработать чек-лист онбординга',
         'status': TaskStatus.DONE.value, 'due': _dt(days=-5),
         'submitted_at': _dt(days=-6), 'done_at': _dt(days=-5),
         'report': 'Чек-лист готов', 'review': 'Принято, отличная работа'},
        {'from': 'director', 'to': 'hr', 'title': 'Провести 1-1',
         'desc': 'Еженедельная встреча с менеджерами',
         'status': TaskStatus.VIEWED.value, 'due': _dt(days=1)},
        {'from': 'director', 'to': 'manager', 'title': 'Обзвонить заявки',
         'desc': 'Обзвонить все новые заявки за неделю',
         'status': TaskStatus.ISSUED.value, 'due': _dt(days=2)},
        {'from': 'director', 'to': 'manager2', 'title': 'Согласовать расписание',
         'desc': 'Согласовать расписание с новым репетитором',
         'status': TaskStatus.ACCEPTED.value, 'due': _dt(days=2)},
        {'from': 'director', 'to': 'manager', 'title': 'Отчёт по воронке',
         'desc': 'Подготовить отчёт за неделю',
         'status': TaskStatus.REVISE.value, 'due': _dt(days=-1),
         'submitted_at': _dt(days=-2),
         'report': 'Отчёт во вложении',
         'review': 'Не хватает данных по конверсии, доработать'},
    ]

    for row in tasks_data:
        existing = Task.query.filter_by(
            title=row['title'], to_user_id=users[row['to']].id
        ).first()
        if not existing:
            db.session.add(Task(
                from_user_id=users[row['from']].id,
                to_user_id=users[row['to']].id,
                title=row['title'],
                description=row['desc'],
                status=row['status'],
                due_date=row.get('due'),
                submitted_report=row.get('report'),
                submitted_at=row.get('submitted_at'),
                done_at=row.get('done_at'),
                review_comment=row.get('review'),
            ))

    db.session.flush()
    print(f"  ✅ Task: {Task.query.count()}")


# ============================================================
# NOTIFICATIONS
# ============================================================

def _create_notifications(users):
    notifs = [
        {'user': 'manager', 'title': 'Новая заявка', 'msg': 'София Белова на пробное по математике',
         'type': 'info', 'sticky': False, 'read': False, 'link': '/leads/3'},
        {'user': 'manager', 'title': 'Задача от директора', 'msg': 'Обзвонить новые заявки до пятницы',
         'type': 'warning', 'sticky': True, 'read': False, 'link': '/tasks/5'},
        {'user': 'manager', 'title': 'Оплата получена', 'msg': 'Артем Кузнецов пополнил баланс на 5000 ₽',
         'type': 'success', 'sticky': False, 'read': True, 'link': '/students/1'},
        {'user': 'director', 'title': 'Задача сдана', 'msg': 'HR сдал «Обновить инструкции»',
         'type': 'info', 'sticky': False, 'read': False, 'link': '/tasks/2'},
        {'user': 'director', 'title': 'Запрос на снятие фиксации',
         'msg': 'Менеджер Смирнова просит снять фиксацию с заявки',
         'type': 'warning', 'sticky': True, 'read': False, 'link': '/leads/7'},
        {'user': 'tutor', 'title': 'Новое занятие', 'msg': 'Артем Кузнецов — четверг, 18:00',
         'type': 'info', 'sticky': False, 'read': False, 'link': '/lessons/4'},
        {'user': 'tutor', 'title': 'Начисление', 'msg': 'Заморожено 1800 ₽ за проведённое занятие',
         'type': 'success', 'sticky': False, 'read': True, 'link': '/tutors/me'},
        {'user': 'parent', 'title': 'Домашнее задание', 'msg': 'Новое ДЗ по математике',
         'type': 'info', 'sticky': False, 'read': False, 'link': '/homework'},
        {'user': 'student_user', 'title': 'Занятие через час', 'msg': 'Математика — 18:00',
         'type': 'warning', 'sticky': True, 'read': False, 'link': '/lessons/4'},
    ]

    for n in notifs:
        existing = Notification.query.filter_by(
            user_id=users[n['user']].id, title=n['title']
        ).first()
        if not existing:
            db.session.add(Notification(
                user_id=users[n['user']].id,
                title=n['title'],
                message=n['msg'],
                type=n['type'],
                is_sticky=n['sticky'],
                is_read=n['read'],
                link=n['link'],
                read_at=_dt(days=-1) if n['read'] else None,
            ))

    db.session.flush()
    print(f"  ✅ Notification: {Notification.query.count()}")


# ============================================================
# CHANGE REQUESTS
# ============================================================

def _create_change_requests(users):
    student_user = users['student_user']
    manager = users['manager']

    requests_data = [
        {'field': 'grade', 'ru': 'Класс', 'current': '9', 'new': '10',
         'reason': 'Перешли в 10 класс в этом учебном году', 'status': 'pending'},
        {'field': 'parent_phone', 'ru': 'Телефон родителя',
         'current': '+7 900 000-00-08', 'new': '+7 900 000-00-88',
         'reason': 'Сменили номер телефона', 'status': 'pending'},
        {'field': 'grade', 'ru': 'Класс', 'current': '8', 'new': '9',
         'reason': 'Перешли в 9 класс', 'status': 'approved',
         'comment': 'Подтверждено, изменения применены',
         'reviewed_at': _dt(days=-10)},
        {'field': 'parent_phone', 'ru': 'Телефон родителя',
         'current': '+7 900 000-00-99', 'new': '+7 900 000-00-98',
         'reason': 'Смена номера', 'status': 'rejected',
         'comment': 'Номер не подтверждён, требуется связаться с менеджером',
         'reviewed_at': _dt(days=-5)},
    ]

    for r in requests_data:
        existing = ChangeRequest.query.filter_by(
            user_id=student_user.id, field_name=r['field'], status=r['status']
        ).first()
        if not existing:
            db.session.add(ChangeRequest(
                user_id=student_user.id,
                manager_id=manager.id,
                field_name=r['field'],
                field_name_ru=r['ru'],
                current_value=r['current'],
                requested_value=r['new'],
                reason=r['reason'],
                status=r['status'],
                review_comment=r.get('comment'),
                reviewed_at=r.get('reviewed_at'),
            ))

    db.session.flush()
    print(f"  ✅ ChangeRequest: {ChangeRequest.query.count()}")


# ============================================================
# SUPPORT TICKETS
# ============================================================

def _create_support_tickets(users):
    tickets = [
        {'user': 'tutor', 'cat': 'faq', 'desc': 'Не могу загрузить ДЗ, файл больше 10 МБ', 'status': 'new'},
        {'user': 'manager', 'cat': 'other', 'desc': 'Фильтр по дате не работает', 'status': 'in_progress'},
        {'user': 'tutor2', 'cat': 'access', 'desc': 'Забыл пароль, не могу войти', 'status': 'resolved'},
        {'user': 'student_user', 'cat': 'password', 'desc': 'Не приходит письмо для сброса пароля', 'status': 'new'},
    ]
    for t in tickets:
        existing = SupportTicket.query.filter_by(
            user_id=users[t['user']].id, category=t['cat']
        ).first()
        if not existing:
            db.session.add(SupportTicket(
                user_id=users[t['user']].id,
                manager_id=users[t['user']].manager_id,
                category=t['cat'],
                email_or_id=users[t['user']].email,
                description=t['desc'],
                status=t['status'],
            ))
    db.session.flush()
    print(f"  ✅ SupportTicket: {SupportTicket.query.count()}")


# ============================================================
# FUNNEL DAILY
# ============================================================

def _create_funnel_daily(users):
    manager = users['manager']
    manager2 = users['manager2']

    for i in range(30):
        day = _d(days=-30 + i)
        for mgr in [manager, manager2]:
            existing = FunnelDaily.query.filter_by(manager_id=mgr.id, date=day).first()
            if not existing:
                responses = random.randint(2, 12)
                read = int(responses * random.uniform(0.6, 0.95))
                answered = int(read * random.uniform(0.5, 0.9))
                costs = responses * random.randint(50, 200)
                db.session.add(FunnelDaily(
                    manager_id=mgr.id,
                    date=day,
                    responses=responses,
                    read=read,
                    answered=answered,
                    costs=costs,
                ))

    db.session.flush()
    print(f"  ✅ FunnelDaily: {FunnelDaily.query.count()}")


# ============================================================
# SYSTEM SETTINGS
# ============================================================

def _create_system_settings():
    settings = [
        ('tax_amount', '15000'),
        ('min_replenishment', '500'),
        ('payment_ttl_days', '3'),
        ('offer_version', '1.0'),
        ('ip_rules_version', '1.0'),
        ('freeze_day_of_week', '0'),
        ('unfreeze_hour', '0'),
        ('console_reserve_hour', '6'),
        ('console_reconcile_hour', '23'),
    ]
    for key, value in settings:
        existing = SystemSettings.query.filter_by(key=key).first()
        if not existing:
            db.session.add(SystemSettings(key=key, value=value))
    db.session.flush()
    print(f"  ✅ SystemSettings: {SystemSettings.query.count()}")


# ============================================================
# GUEST ACCOUNTS + SESSIONS
# ============================================================

def _create_guest_accounts(users):
    if not GuestAccount.query.filter_by(messenger=Messenger.TELEGRAM.value).first():
        db.session.add(GuestAccount(
            messenger=Messenger.TELEGRAM.value,
            messenger_id='@guest_test',
            timezone='Europe/Moscow',
            user_id=users['guest'].id,
        ))

    if not GuestAccount.query.filter_by(messenger=Messenger.MAX.value).first():
        db.session.add(GuestAccount(
            messenger=Messenger.MAX.value,
            messenger_id='max_guest_123',
            timezone='Europe/Moscow',
            user_id=None,
        ))

    trial_lessons = Lesson.query.filter_by(is_trial=True).all()
    for lesson in trial_lessons:
        existing = GuestSession.query.filter_by(lesson_id=lesson.id).first()
        if not existing and lesson.guest_code:
            GuestSession.create(lesson_id=lesson.id, ttl_days=7)

    db.session.flush()
    print(f"  ✅ GuestAccount: {GuestAccount.query.count()}")
    print(f"  ✅ GuestSession: {GuestSession.query.count()}")


# ============================================================
# MAIN
# ============================================================

def create_test_data():
    """Создаёт все тестовые данные."""
    print("🔄 Создание тестовых данных...")
    print("=" * 50)

    users = _create_users()
    subjects = _create_subjects()

    # ⬇️ НОВОЕ: связь репетитор ↔ предмет (несколько предметов у одного)
    _create_tutor_subjects(users, subjects)

    _create_rate_cards(users, subjects)
    _create_tutor_wallets(users)
    students = _create_students(users)
    _create_client_wallets(students)
    ss_map = _create_student_subjects(users, students, subjects)
    leads = _create_leads(users, subjects)
    lessons = _create_lessons(users, students, ss_map, leads)
    _create_tochka_transactions(students)
    _create_document_acceptance(students, leads)
    _create_manager_invite_codes(users, students)
    _create_console_tasks(users)
    _create_audit_logs(users, lessons, students)
    _create_homework(users, students, lessons)
    _create_lesson_logs(users, lessons)
    _create_series(students, ss_map)
    _create_tasks(users)
    _create_notifications(users)
    _create_change_requests(users)
    _create_support_tickets(users)
    _create_funnel_daily(users)
    _create_system_settings()
    _create_guest_accounts(users)

    db.session.commit()

    _print_summary()
    return True


def _print_summary():
    print("\n" + "=" * 50)
    print("✅ ТЕСТОВЫЕ ДАННЫЕ УСПЕШНО СОЗДАНЫ!")
    print("=" * 50)

    print(f"\n📧 ЛОГИНЫ (пароль для всех: 123456):")
    print(f"   👔 Директор:    director@crm.ru")
    print(f"   👩‍💼 Менеджер:    manager@crm.ru")
    print(f"   👨‍💼 Менеджер:    manager2@crm.ru")
    print(f"   👩‍🏫 Репетитор:   tutor@crm.ru   (Ольга, Мат.проф + Мат.база + Физика)")
    print(f"   👨‍🏫 Репетитор:   tutor2@crm.ru  (Сергей, Физика + Информатика)")
    print(f"   👩‍🏫 Репетитор:   tutor3@crm.ru  (Елена, Мат.проф)")
    print(f"   👨‍🏫 Репетитор:   tutor4@crm.ru  (Павел, Русский — неактивный)")
    print(f"   👩‍🏫 Репетитор:   tutor5@crm.ru  (Наталья, Мат.проф + Мат.база + Информатика)")
    print(f"   👨‍🏫 Репетитор:   tutor6@crm.ru  (Михаил, Русский + Информатика)")
    print(f"   👩‍💼 HR:          hr@crm.ru")
    print(f"   👩 Родитель:     parent@crm.ru")
    print(f"   👦 Ученик:       student@crm.ru  (Артём)")
    print(f"   👦 Ученик:       student2@crm.ru (Мария)")
    print(f"   👦 Ученик:       student3@crm.ru (Иван)")
    print(f"   👤 Гость:        guest@crm.ru")

    print(f"\n📊 СТАТИСТИКА:")
    stats = [
        ('Пользователей', User.query.count()),
        ('Предметов', SubjectCatalog.query.count()),
        ('TutorSubject', TutorSubject.query.count()),
        ('RateCard', RateCard.query.count()),
        ('Учеников', Student.query.count()),
        ('StudentSubject', StudentSubject.query.count()),
        ('Lead', Lead.query.count()),
        ('Lesson', Lesson.query.count()),
        ('LessonLog', LessonLog.query.count()),
        ('Homework', Homework.query.count()),
        ('Series', Series.query.count()),
        ('ClientWallet', ClientWallet.query.count()),
        ('TutorWallet', TutorWallet.query.count()),
        ('TochkaTransaction', TochkaTransaction.query.count()),
        ('DocumentAcceptanceLog', DocumentAcceptanceLog.query.count()),
        ('ManagerInviteCode', ManagerInviteCode.query.count()),
        ('ConsoleWeeklyTask', ConsoleWeeklyTask.query.count()),
        ('ConsolePayoutBatch', ConsolePayoutBatch.query.count()),
        ('AuditLog', AuditLog.query.count()),
        ('Task', Task.query.count()),
        ('Notification', Notification.query.count()),
        ('ChangeRequest', ChangeRequest.query.count()),
        ('SupportTicket', SupportTicket.query.count()),
        ('FunnelDaily', FunnelDaily.query.count()),
        ('SystemSettings', SystemSettings.query.count()),
        ('GuestAccount', GuestAccount.query.count()),
        ('GuestSession', GuestSession.query.count()),
    ]
    for name, count in stats:
        print(f"   {name:<24} {count}")