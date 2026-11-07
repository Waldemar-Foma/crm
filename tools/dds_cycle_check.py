"""
Проверка цикла ДДС на примере из задания.

Петя: математика 1000 ₽/час, физика 1400 ₽/час.
Вася: 500 ₽/час.
Неделя 1: 2 ч математики и 1 ч физики проведены и выставлены.
Плюс один лишний час физики, который в счёт не входит — он не должен попасть в выплату.
Неделя 2: задание в Консоли и выплата 3 × 500 = 1500 ₽.

База — отдельный sqlite-файл, рабочая PostgreSQL не изменяется.
Ссылка на оплату запрашивается у песочницы Точки.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

DB_PATH = ROOT / 'dds_cycle_test.db'
if DB_PATH.exists():
    DB_PATH.unlink()
os.environ['FLASK_ENV'] = 'development'
os.environ['DATABASE_URL'] = 'sqlite:///' + DB_PATH.as_posix()
os.environ['DEV_DATABASE_URL'] = 'sqlite:///' + DB_PATH.as_posix()
os.environ['TOCHKA_SANDBOX'] = 'true'
os.environ['TOCHKA_SSL_VERIFY'] = 'false'

from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import (
    User, Student, StudentSubject, SubjectCatalog, Lesson,
    ConsoleWeeklyTask,
)
from app.models.enums import Role, StudentStatus, LessonOutcome, PayoutStatus
from app.services.tochka_service import TochkaService
from app.services.console_service import ConsoleService


def fail(msg: str) -> None:
    print('FAIL:', msg)
    sys.exit(1)


def ok(msg: str) -> None:
    print('OK  ', msg)


def user(email, name, role, phone=None):
    row = User(
        email=email,
        password_hash=generate_password_hash('dds-demo'),
        full_name=name,
        role=role,
        is_active=True,
        phone=phone,
        hourly_rate=500 if role == Role.TUTOR.value else None,
    )
    db.session.add(row)
    db.session.flush()
    return row


def subject(code, name):
    row = SubjectCatalog(
        code=code,
        full_name=name,
        abbreviation=code[:8],
        color_hex='#5B4FD6',
        is_active=True,
    )
    db.session.add(row)
    db.session.flush()
    return row


def lesson(student, ss, tutor, when):
    row = Lesson(
        student_id=student.id,
        student_subject_id=ss.id,
        tutor_id=tutor.id,
        scheduled_at=when,
        duration_hours=Decimal('1.00'),
        outcome=LessonOutcome.CONDUCTED.value,
        is_trial=False,
        is_paid=False,
        payout_status=PayoutStatus.PENDING.value,
        tutor_earned_rub=int(ss.tutor_rate_snapshot),
    )
    db.session.add(row)
    db.session.flush()
    return row


def main():
    app = create_app()
    with app.app_context():
        db.create_all()

        director = user('dds-director@local', 'Руководитель', Role.DIRECTOR.value)
        tutor = user('dds-vasya@local', 'Вася', Role.TUTOR.value, phone='79001112233')
        manager = director
        student = Student(
            full_name='Петя',
            email='petya@example.com',
            phone='79007654321',
            manager_id=manager.id,
            status=StudentStatus.NEW.value,
            source='DDS',
        )
        db.session.add(student)
        db.session.flush()

        math = subject('DDS_MATH', 'Математика')
        phys = subject('DDS_PHYS', 'Физика')
        math_ss = StudentSubject(
            student_id=student.id, subject_id=math.id, tutor_id=tutor.id,
            work_type='PROGRESS', client_price=1000, tutor_rate_snapshot=500,
            spread=500, is_active=True,
        )
        phys_ss = StudentSubject(
            student_id=student.id, subject_id=phys.id, tutor_id=tutor.id,
            work_type='PROGRESS', client_price=1400, tutor_rate_snapshot=500,
            spread=900, is_active=True,
        )
        db.session.add_all([math_ss, phys_ss])
        db.session.flush()

        start = datetime.utcnow() - timedelta(days=6)
        lesson(student, math_ss, tutor, start)
        lesson(student, math_ss, tutor, start + timedelta(days=1))
        paid_phys = lesson(student, phys_ss, tutor, start + timedelta(days=2))
        extra_phys = lesson(student, phys_ss, tutor, start + timedelta(days=3))
        db.session.commit()

        invoice = TochkaService.create_invoice_from_hours(
            student.id,
            tutor.id,
            [
                {'student_subject_id': math_ss.id, 'hours': 2},
                {'student_subject_id': phys_ss.id, 'hours': 1},
            ],
        )
        db.session.commit()

        if invoice['amount'] != 3400:
            fail(f"сумма счёта {invoice['amount']}, ожидали 3400")
        ok(f"ссылка Точки: {invoice['payment_link']}")
        ok(f"сумма для клиента 3400 ₽, в ответе репетитору часы: {invoice['hours']}")

        paid = TochkaService.simulate_payment(invoice['transaction_id'])
        db.session.commit()
        if paid['status'] != 'paid':
            fail(paid)
        if paid['lessons_paid'] != 3:
            fail(f"погашено занятий {paid['lessons_paid']}, ожидали 3")
        ok('оплата проведена, 3 занятия закрыты, лишний час физики не тронут')

        repeat = TochkaService.handle_webhook({
            'payment_id': invoice['payment_id'],
            'status': 'PAID',
        })
        db.session.commit()
        if repeat.get('status') != 'already_paid':
            fail(f"повтор вебхука: {repeat}")
        ok('повторный вебхук не зачисляет часы второй раз')

        db.session.refresh(student)
        if student.status != StudentStatus.ACTIVE.value:
            fail(f'статус ученика {student.status}')
        ok('первая оплата перевела ученика в «активный»')

        db.session.refresh(extra_phys)
        if extra_phys.is_paid:
            fail('лишний час физики оказался оплачен')
        ok('час вне счёта остался неоплаченным')

        issued = ConsoleService.issue_tasks_for_paid_hours(director.id)
        if len(issued['created']) != 1:
            fail(f"заданий {issued}")
        task_row = issued['created'][0]
        if task_row['amount'] != 1500 or task_row['hours'] != 3:
            fail(f"задание {task_row}, ожидали 3 часа и 1500 ₽")
        ok(f"задание Консоли {task_row['console_task_id']}: 3 ч × 500 ₽ = 1500 ₽")

        linked = Lesson.query.filter_by(weekly_task_id=task_row['task_id']).count()
        if linked != 3:
            fail(f'к заданию привязано {linked} занятий')
        if extra_phys.weekly_task_id:
            fail('неоплаченный час попал в задание')
        ok('в задание вошли только оплаченные часы')

        payout = ConsoleService.pay_issued_tasks(
            director.id,
            'Выплата репетиторам за уже проведённые и оплаченные клиентами часы',
        )
        if payout['total_paid'] != 1500:
            fail(f"выплачено {payout['total_paid']}")
        paid_lessons = Lesson.query.filter_by(
            tutor_id=tutor.id,
            payout_status=PayoutStatus.PAID.value,
        ).count()
        if paid_lessons != 3:
            fail(f'статус «выплачено» у {paid_lessons} занятий')
        task = ConsoleWeeklyTask.query.get(task_row['task_id'])
        if task.status != 'PAID':
            fail(f'статус задания {task.status}')
        ok('выплата 1500 ₽, занятия в статусе «выплачено»')

        frozen_left = Lesson.query.filter_by(id=extra_phys.id).first()
        if frozen_left.payout_status == PayoutStatus.PAID.value:
            fail('неоплаченный час выплачен')
        ok('цикл Петя → Вася → ИП закрыт')
        print('ALL PASSED')


if __name__ == '__main__':
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:
        print('FAIL:', exc)
        raise
