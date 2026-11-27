"""Проверки исправлений по аудиту: вебхук Точки, доступ, ставка, выплаты, ученики, заявки."""
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from decimal import Decimal

_fd, _DB_PATH = tempfile.mkstemp(suffix='.db')
os.close(_fd)
os.environ['FLASK_ENV'] = 'development'
os.environ['DEV_DATABASE_URL'] = 'sqlite:///' + _DB_PATH.replace('\\', '/')
os.environ['SECRET_KEY'] = 'test-secret'
os.environ['TOCHKA_SANDBOX'] = 'false'
os.environ['TOCHKA_CUSTOMER_CODE'] = ''
os.environ['TOCHKA_MERCHANT_ID'] = ''
os.environ['TOCHKA_ACCOUNT_ID'] = ''
os.environ['CONSOLE_API_TOKEN'] = ''

from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm
import jwt
from werkzeug.security import generate_password_hash

from app import create_app, db, login_manager
import app.models  # noqa: F401
from app.models import (
    ClientWallet, ConsoleWeeklyTask, Lead, Lesson, RateCard, Student, StudentSubject,
    SubjectCatalog, TochkaTransaction, TutorWallet, User,
)
from app.models.enums import (
    ConsoleTaskStatus, LeadOutcome, LeadStatus, LessonOutcome, PayoutStatus, Role,
    StudentStatus, TochkaPaymentStatus,
)
from app.services.balance_service import BalanceService
from app.services.console_service import ConsoleService
from app.services.dynamic_rate import quote_rate
from app.services.lesson_service import LessonService
from app.services.tochka_service import TochkaService, TochkaSignatureError


def _jwk_pair():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(RSAAlgorithm.to_jwk(private.public_key()))
    return private, jwk


_PRIVATE, _JWK = _jwk_pair()
APP = create_app()
APP.config['TESTING'] = True
APP.config['TOCHKA_WEBHOOK_JWK'] = json.dumps(_JWK)
login_manager.session_protection = None


def _sign(claims: dict) -> str:
    token = jwt.encode(claims, _PRIVATE, algorithm='RS256')
    return token if isinstance(token, str) else token.decode()


class AuditFixesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = APP.app_context()
        cls.ctx.push()
        db.create_all()
        db.session.expire_on_commit = False

    @classmethod
    def tearDownClass(cls):
        db.session.remove()
        db.drop_all()
        cls.ctx.pop()
        try:
            os.remove(_DB_PATH)
        except OSError:
            pass

    def setUp(self):
        db.session.remove()
        db.session.expire_on_commit = False
        for table in reversed(db.metadata.sorted_tables):
            db.session.execute(table.delete())
        db.session.commit()
        from flask import g
        g.pop('_login_user', None)

    def _user(self, role, email, student_id=None, manager_id=None):
        user = User(
            email=email,
            password_hash=generate_password_hash('secret'),
            full_name=email,
            role=role,
            is_active=True,
            student_id=student_id,
            manager_id=manager_id,
        )
        db.session.add(user)
        db.session.flush()
        return user

    def _subject(self):
        row = SubjectCatalog(code='math', full_name='Математика', abbreviation='МАТ')
        db.session.add(row)
        db.session.flush()
        return row

    def _student_bundle(self, work_type='PROGRESS'):
        director = self._user(Role.DIRECTOR.value, 'director@test.local')
        manager = self._user(Role.MANAGER.value, 'manager@test.local')
        tutor = self._user(Role.TUTOR.value, 'tutor@test.local', manager_id=manager.id)
        subject = self._subject()
        db.session.add(RateCard(
            tutor_id=tutor.id, work_type=work_type, subject_id=subject.id, rate=900, position=1,
        ))
        student = Student(
            full_name='Ученик',
            email='pupil@test.local',
            manager_id=manager.id,
            status=StudentStatus.NEW.value,
            source='MANUAL',
        )
        db.session.add(student)
        db.session.flush()
        ss = StudentSubject(
            student_id=student.id,
            subject_id=subject.id,
            tutor_id=tutor.id,
            work_type=work_type,
            client_price=2400,
            tutor_rate_snapshot=900,
            spread=1500,
        )
        db.session.add(ss)
        db.session.flush()
        return director, manager, tutor, student, ss

    def _login(self, client, user):
        from flask import g
        g.pop('_login_user', None)
        with client.session_transaction() as sess:
            sess['_user_id'] = str(user.id)
            sess['_fresh'] = True
            sess['csrf_token'] = 'tok'
            sess['csrf_token_created'] = datetime.utcnow().isoformat()

    def test_unsigned_webhook_does_not_credit(self):
        _, _, _, student, _ = self._student_bundle()
        txn = TochkaTransaction(
            student_id=student.id,
            amount=Decimal('1500.00'),
            payment_link='https://pay.example/1',
            payment_id='order-1',
            status=TochkaPaymentStatus.PENDING.value,
            expires_at=datetime.utcnow() + timedelta(days=3),
        )
        db.session.add(txn)
        BalanceService.create_client_wallet(student.id)
        db.session.commit()
        client = APP.test_client()
        forged = client.post('/api/webhooks/tochka', json={
            'payment_id': 'order-1', 'status': 'PAID', 'amount': '1500.00',
        })
        self.assertEqual(forged.status_code, 401)
        missing = client.post('/api/webhooks/tochka/test', json={'payment_id': 'order-1'})
        self.assertEqual(missing.status_code, 404)
        wallet = ClientWallet.query.filter_by(student_id=student.id).one()
        self.assertEqual(Decimal(str(wallet.balance)), Decimal('0.00'))
        self.assertEqual(TochkaTransaction.query.get(txn.id).status, TochkaPaymentStatus.PENDING.value)

    def test_signed_webhook_is_idempotent_and_checks_amount(self):
        _, _, _, student, _ = self._student_bundle()
        txn = TochkaTransaction(
            student_id=student.id,
            amount=Decimal('1500.00'),
            payment_link='https://pay.example/2',
            payment_id='order-2',
            status=TochkaPaymentStatus.PENDING.value,
            expires_at=datetime.utcnow() + timedelta(days=3),
        )
        db.session.add(txn)
        BalanceService.create_client_wallet(student.id)
        db.session.commit()
        client = APP.test_client()
        bad = _sign({
            'webhookType': 'acquiringInternetPayment',
            'paymentLinkId': 'order-2',
            'operationId': 'op-2',
            'status': 'APPROVED',
            'amount': '1.00',
        })
        rejected = client.post('/api/webhooks/tochka/acquiring', data=bad, content_type='text/plain')
        self.assertEqual(rejected.status_code, 200)
        self.assertEqual(rejected.get_json()['status'], 'rejected')
        self.assertEqual(TochkaTransaction.query.get(txn.id).status, TochkaPaymentStatus.PENDING.value)

        good = _sign({
            'webhookType': 'acquiringInternetPayment',
            'paymentLinkId': 'order-2',
            'operationId': 'op-2',
            'status': 'APPROVED',
            'amount': '1500.00',
        })
        first = client.post('/api/webhooks/tochka', data=good, content_type='text/plain')
        second = client.post('/api/webhooks/tochka', data=good, content_type='text/plain')
        self.assertEqual(first.get_json()['status'], 'paid')
        self.assertIn(second.get_json()['status'], ('duplicate', 'already_paid'))
        wallet = ClientWallet.query.filter_by(student_id=student.id).one()
        self.assertEqual(Decimal(str(wallet.balance)), Decimal('1500.00'))
        self.assertEqual(Student.query.get(student.id).status, StudentStatus.ACTIVE.value)

    def test_unverified_handle_webhook_refuses(self):
        with self.assertRaises(TochkaSignatureError):
            TochkaService.handle_webhook({'payment_id': 'x', 'status': 'PAID', 'amount': '1'})

    def test_lessons_are_scoped_and_hide_tutor_money(self):
        _, manager, tutor, student, ss = self._student_bundle()
        other = self._user(Role.TUTOR.value, 'other-tutor@test.local')
        parent = self._user(Role.PARENT.value, 'parent@test.local', student_id=student.id)
        pupil = self._user(Role.STUDENT.value, 'pupil-user@test.local', student_id=student.id)
        stranger = Student(
            full_name='Чужой', manager_id=manager.id, status=StudentStatus.NEW.value, source='MANUAL',
        )
        db.session.add(stranger)
        db.session.flush()
        when = datetime(2026, 11, 2, 12, 0)
        own = Lesson(
            student_id=student.id, student_subject_id=ss.id, tutor_id=tutor.id,
            scheduled_at=when, duration_hours=Decimal('1.00'), tutor_earned_rub=600,
            payout_status=PayoutStatus.PENDING.value,
        )
        foreign = Lesson(
            student_id=stranger.id, tutor_id=other.id,
            scheduled_at=when, duration_hours=Decimal('1.00'), tutor_earned_rub=900,
            payout_status=PayoutStatus.PENDING.value,
        )
        db.session.add_all([own, foreign])
        db.session.commit()
        start, end = datetime(2026, 11, 1), datetime(2026, 11, 8)
        self.assertEqual(len(LessonService.get_lessons(start, end, tutor)), 1)
        self.assertEqual(LessonService.get_lessons(start, end, tutor)[0].id, own.id)
        self.assertEqual(len(LessonService.get_lessons(start, end, parent)), 1)
        self.assertEqual(len(LessonService.get_lessons(start, end, pupil)), 1)
        self.assertEqual(len(LessonService.get_lessons(start, end, other)), 1)
        self.assertEqual(LessonService.get_lessons(start, end, other)[0].id, foreign.id)

        client = APP.test_client()
        self._login(client, tutor)
        response = client.get('/api/lessons/?start=2026-11-01T00:00:00&end=2026-11-08T00:00:00')
        body = response.get_json()
        self.assertEqual(len(body['lessons']), 1)
        self.assertNotIn('tutor_earned_rub', body['lessons'][0])
        wallet = client.get(f'/api/wallet/client?student_id={student.id}')
        self.assertEqual(wallet.status_code, 403)
        txns = client.get(f'/api/wallet/client/transactions?student_id={student.id}')
        self.assertEqual(txns.status_code, 403)

    def test_rate_snapshot_is_stable_and_unknown_work_is_explicit(self):
        with self.assertRaises(ValueError):
            quote_rate('CONTROL', weekly_hours=0, active_days=0, minutes=60)
        quoted = quote_rate('PROGRESS', weekly_hours=0, active_days=0, minutes=90)
        self.assertEqual(quoted['rate'], 600)
        self.assertEqual(quoted['payout'], 900)

        _, manager, tutor, student, ss = self._student_bundle()
        lesson = Lesson(
            student_id=student.id, student_subject_id=ss.id, tutor_id=tutor.id,
            scheduled_at=datetime(2026, 11, 3, 10, 0), duration_hours=Decimal('1.00'),
            payout_status=PayoutStatus.PENDING.value,
        )
        db.session.add(lesson)
        db.session.commit()
        LessonService.close_lesson(lesson.id, tutor, LessonOutcome.CONDUCTED.value, 'провели')
        db.session.commit()
        lesson = Lesson.query.get(lesson.id)
        self.assertEqual(lesson.tutor_earned_rub, 600)
        self.assertEqual(lesson.rate_per_hour, 600)
        self.assertEqual(lesson.client_amount_rub, 2400)
        ss.tutor_rate_snapshot = 100
        ss.client_price = 5000
        db.session.commit()
        earned = BalanceService.mark_lesson_client_paid(lesson)
        again = BalanceService.mark_lesson_client_paid(lesson)
        db.session.commit()
        wallet = TutorWallet.query.filter_by(tutor_id=tutor.id).one()
        self.assertEqual(earned, 600)
        self.assertEqual(again, 0)
        self.assertEqual(wallet.frozen_balance, 600)
        self.assertEqual(Lesson.query.get(lesson.id).tutor_earned_rub, 600)
        self.assertEqual(Lesson.query.get(lesson.id).client_amount_rub, 2400)
        with self.assertRaises(ValueError):
            LessonService.close_lesson(lesson.id, manager, LessonOutcome.CONDUCTED.value, 'ещё раз')

    def test_console_paid_requires_remote_confirmation_and_uses_hours(self):
        self.assertEqual(ConsoleService.hours_quantity(1.5), 1.5)
        self.assertEqual(ConsoleService.hours_quantity(2), 2)
        self.assertEqual(ConsoleService.hours_quantity(0), 0)

        _, _, tutor, student, ss = self._student_bundle()
        lesson = Lesson(
            student_id=student.id, student_subject_id=ss.id, tutor_id=tutor.id,
            scheduled_at=datetime(2026, 11, 4, 10, 0), duration_hours=Decimal('1.50'),
            outcome=LessonOutcome.CONDUCTED.value, is_paid=True,
            tutor_earned_rub=900, payout_status=PayoutStatus.FROZEN.value,
            rate_per_hour=600,
        )
        db.session.add(lesson)
        db.session.flush()
        task = ConsoleWeeklyTask(
            tutor_id=tutor.id,
            week_start=datetime(2026, 11, 2).date(),
            week_end=datetime(2026, 11, 8).date(),
            reserve_task_id='remote-1',
            status=ConsoleTaskStatus.RESERVED.value,
            conducted_lessons_count=1,
            conducted_hours=Decimal('1.50'),
            total_payout_amount=900,
        )
        db.session.add(task)
        db.session.flush()
        lesson.weekly_task_id = task.id
        db.session.add(TutorWallet(tutor_id=tutor.id, frozen_balance=900, available_balance=0, total_withdrawn=0))
        director = User.query.filter_by(role=Role.DIRECTOR.value).first()
        db.session.commit()

        class Fake:
            def __init__(self, status):
                self.status = status
                self.quantity = None

            def get_task_details(self, _task_id):
                return {'contract_signing_status': 'signed', 'duties': [{'id': 'duty-1'}]}

            def update_duty_quantity(self, _duty_id, quantity, price=None, duty=None):
                self.quantity = quantity
                return {}

            def accept_task(self, _task_id):
                return {}

            def finalize_task(self, _task_id, act_date=None):
                return {'id': 'act-9'}

            def sign_act(self, _act_id):
                return {}

            def pay_act(self, _act_id):
                return {}

            def get_act_details(self, _act_id):
                return {'id': 'act-9', 'status': self.status, 'payment': {}}

        pending = Fake('accepted')
        original = ConsoleService._client_or_mock
        ConsoleService._client_or_mock = staticmethod(lambda: pending)
        try:
            result = ConsoleService.pay_issued_tasks(director.id, 'Подтверждённая причина выплаты репетитору')
            self.assertEqual(result['paid'], [])
            self.assertTrue(result['errors'])
            self.assertNotEqual(ConsoleWeeklyTask.query.get(task.id).status, ConsoleTaskStatus.PAID.value)
            self.assertEqual(TutorWallet.query.filter_by(tutor_id=tutor.id).one().frozen_balance, 900)
            self.assertEqual(float(pending.quantity), 1.5)

            pending.status = 'paid'
            ConsoleWeeklyTask.query.get(task.id).additional_task_id = 'act_act-9'
            db.session.commit()
            result = ConsoleService.pay_issued_tasks(director.id, 'Подтверждённая причина выплаты репетитору')
            self.assertEqual(len(result['paid']), 1)
            self.assertEqual(ConsoleWeeklyTask.query.get(task.id).status, ConsoleTaskStatus.PAID.value)
            self.assertEqual(Lesson.query.get(lesson.id).payout_status, PayoutStatus.PAID.value)
            self.assertEqual(TutorWallet.query.filter_by(tutor_id=tutor.id).one().total_withdrawn, 900)
        finally:
            ConsoleService._client_or_mock = original

    def test_student_api_creates_real_rows_and_rejects_garbage(self):
        _, manager, tutor, _, _ = self._student_bundle()
        subject = SubjectCatalog.query.first()
        manager_id = manager.id
        tutor_id = tutor.id
        subject_id = subject.id
        db.session.commit()
        manager = User.query.filter_by(email='manager@test.local').one()
        tutor = User.query.filter_by(email='tutor@test.local').one()
        manager_id = manager.id
        tutor_id = tutor.id
        client = APP.test_client()
        self._login(client, manager)
        empty = client.post('/api/students/', json={'full_name': 'Без предмета'}, headers={'X-CSRFToken': 'tok'})
        self.assertEqual(empty.status_code, 400, empty.get_data(as_text=True))
        created = client.post('/api/students/', json={
            'full_name': 'Новый ученик',
            'subject_id': subject_id,
            'tutor_id': tutor_id,
            'work_type': 'PROGRESS',
            'client_price': 2500,
            'email': 'new-pupil@test.local',
        }, headers={'X-CSRFToken': 'tok'})
        self.assertEqual(created.status_code, 201)
        body = created.get_json()
        self.assertTrue(Student.query.get(body['id']))
        self.assertEqual(body['tutor_rate_snapshot'], 900)
        self.assertEqual(body['manager_id'], manager_id)
        detail = client.get(f"/api/students/{body['id']}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.get_json()['full_name'], 'Новый ученик')
        self.assertEqual(detail.get_json()['email'], 'new-pupil@test.local')
        self._user(Role.TUTOR.value, 'outsider@test.local')
        db.session.commit()
        other = User.query.filter_by(email='outsider@test.local').one()
        self.assertNotEqual(other.id, tutor_id)
        self.assertEqual(other.role, Role.TUTOR.value)
        outsider = APP.test_client()
        self._login(outsider, other)
        hidden = outsider.get(f"/api/students/{body['id']}")
        self.assertEqual(hidden.status_code, 403)

    def test_lead_conversion_keeps_owner_and_email(self):
        _, manager, tutor, _, ss = self._student_bundle()
        director = User.query.filter_by(role=Role.DIRECTOR.value).one()
        lead = Lead(
            manager_id=manager.id,
            tutor_id=tutor.id,
            subject_id=ss.subject_id,
            student_name='Из заявки',
            student_email='lead-mail@test.local',
            work_type='PROGRESS',
            client_price=2400,
            tutor_rate_snapshot=900,
            spread=1500,
            is_fixed=True,
            trial_status=LeadStatus.TRIAL_CONDUCTED.value,
            outcome=LeadOutcome.AGREED.value,
        )
        db.session.add(lead)
        db.session.commit()
        converted = BalanceService.finalize_lead_conversion(lead)
        db.session.commit()
        student = converted['student']
        self.assertEqual(student.manager_id, manager.id)
        self.assertNotEqual(student.manager_id, director.id)
        self.assertEqual(student.email, 'lead-mail@test.local')
        self.assertEqual(converted['user'].email, student.email)
        self.assertIsNotNone(lead.converted_at)
        self.assertEqual(converted['invite'].manager_id, manager.id)
        with self.assertRaises(ValueError):
            BalanceService.finalize_lead_conversion(lead)

    def test_tutor_repeat_is_a_month_proposal_until_director_accepts(self):
        from app.models import LessonProposal
        from app.utils.datetime_utils import DateTimeUtils

        director, _, tutor, _, ss = self._student_bundle()
        tutor.timezone = 'Europe/Moscow'
        db.session.commit()
        client = APP.test_client()
        self._login(client, tutor)
        response = client.post('/lessons/create', data={
            'student_subject_id': ss.id,
            'date': '2026-03-03',
            'time': '10:00',
            'duration_hours': '1',
            'repeat': 'on',
            'repeat_until': '2026-12-31',
        }, headers={'X-Requested-With': 'XMLHttpRequest'})
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        body = response.get_json()
        self.assertTrue(body['ok'])
        self.assertEqual(len(body['proposal_ids']), 5)
        self.assertEqual(Lesson.query.filter_by(student_subject_id=ss.id).count(), 0)
        self.assertEqual(
            {row.month_key for row in LessonProposal.query.all()},
            {'2026-03'},
        )

        self._login(client, director)
        one = body['proposal_ids'][0]
        accepted = client.post('/lessons/plan/accept', data={
            'csrf_token': 'tok',
            'ids': one,
        })
        self.assertEqual(accepted.status_code, 302)
        self.assertEqual(Lesson.query.filter_by(student_subject_id=ss.id).count(), 1)
        self.assertEqual(LessonProposal.query.get(one).status, 'accepted')

        rest = client.post('/lessons/plan/accept', data={
            'csrf_token': 'tok',
            'all': '1',
            'tutor_id': tutor.id,
            'month': '2026-03',
        })
        self.assertEqual(rest.status_code, 302)
        self.assertEqual(Lesson.query.filter_by(student_subject_id=ss.id).count(), 5)
        self.assertEqual(LessonProposal.query.filter_by(status='pending').count(), 0)
        first = DateTimeUtils.to_user_timezone(
            Lesson.query.order_by(Lesson.scheduled_at).first().scheduled_at,
            'Europe/Moscow',
        )
        self.assertEqual(first.strftime('%Y-%m-%d %H:%M'), '2026-03-03 10:00')

    def test_copy_previous_month_proposes_the_same_weekday(self):
        from app.models import LessonProposal
        from app.services.lesson_service import LessonService
        from app.utils.datetime_utils import DateTimeUtils

        _, _, tutor, _, ss = self._student_bundle()
        tutor.timezone = 'Europe/Moscow'
        LessonService.create_lesson(
            student_subject_id=ss.id,
            scheduled_at=DateTimeUtils.parse_wall(datetime(2026, 2, 3, 10, 0), 'Europe/Moscow'),
            user=tutor,
            duration_hours=1,
        )
        db.session.commit()
        client = APP.test_client()
        self._login(client, tutor)
        response = client.post('/lessons/plan/copy', data={
            'csrf_token': 'tok',
            'month': '2026-03',
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(LessonProposal.query.filter_by(status='pending').count(), 5)
        self.assertEqual(Lesson.query.filter_by(student_subject_id=ss.id).count(), 1)

    def test_profile_settings_save_name_phone_and_email(self):
        tutor = self._user(Role.TUTOR.value, 'own@test.local')
        db.session.commit()
        client = APP.test_client()
        self._login(client, tutor)
        saved = client.put('/api/profile/settings', json={
            'full_name': 'Анна Репетитор',
            'phone': '+79990001122',
            'email': 'anna@test.local',
        }, headers={'X-CSRFToken': 'tok'})
        self.assertEqual(saved.status_code, 200, saved.get_data(as_text=True))
        self.assertTrue(saved.get_json()['success'])
        fresh = User.query.get(tutor.id)
        self.assertEqual(fresh.full_name, 'Анна Репетитор')
        self.assertEqual(fresh.phone, '+79990001122')
        self.assertEqual(fresh.email, 'anna@test.local')
        self.assertEqual(fresh.role, Role.TUTOR.value)


class PkmLessonMenuTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = APP.app_context()
        cls.ctx.push()
        db.create_all()
        db.session.expire_on_commit = False

    @classmethod
    def tearDownClass(cls):
        db.session.remove()
        cls.ctx.pop()

    def setUp(self):
        db.session.remove()
        db.session.expire_on_commit = False
        for table in reversed(db.metadata.sorted_tables):
            db.session.execute(table.delete())
        db.session.commit()
        from flask import g
        g.pop('_login_user', None)

    def _user(self, role, email, manager_id=None):
        user = User(
            email=email,
            password_hash=generate_password_hash('secret'),
            full_name=email,
            role=role,
            is_active=True,
            manager_id=manager_id,
            timezone='UTC',
        )
        db.session.add(user)
        db.session.flush()
        return user

    def _login(self, client, user):
        from flask import g
        g.pop('_login_user', None)
        with client.session_transaction() as sess:
            sess['_user_id'] = str(user.id)
            sess['_fresh'] = True
            sess['csrf_token'] = 'tok'
            sess['csrf_token_created'] = datetime.utcnow().isoformat()

    def _bundle(self, manager_email='manager@test.local', tutor_email='tutor@test.local'):
        director = self._user(Role.DIRECTOR.value, 'director-' + manager_email)
        manager = self._user(Role.MANAGER.value, manager_email)
        tutor = self._user(Role.TUTOR.value, tutor_email, manager_id=manager.id)
        subject = SubjectCatalog(code='math-' + manager_email, full_name='Математика', abbreviation='МАТ')
        db.session.add(subject)
        db.session.flush()
        student = Student(
            full_name='Ученик ' + manager_email,
            email='pupil-' + manager_email,
            manager_id=manager.id,
            status=StudentStatus.NEW.value,
            source='MANUAL',
        )
        db.session.add(student)
        db.session.flush()
        ss = StudentSubject(
            student_id=student.id,
            subject_id=subject.id,
            tutor_id=tutor.id,
            work_type='PROGRESS',
            client_price=2400,
            tutor_rate_snapshot=900,
            spread=1500,
            is_active=True,
        )
        db.session.add(ss)
        db.session.flush()
        lesson = LessonService.create_lesson(
            student_subject_id=ss.id,
            scheduled_at=datetime(2026, 11, 27, 10, 0),
            user=director,
            duration_hours=1,
        )
        db.session.commit()
        return director, manager, tutor, student, ss, lesson

    def _post(self, client, action, payload):
        return client.post(
            '/api/pkm/' + action,
            json=payload,
            headers={'X-CSRFToken': 'tok'},
        )

    def test_edit_move_close_and_cancel_persist(self):
        _, manager, _, _, _, lesson = self._bundle()
        client = APP.test_client()
        self._login(client, manager)

        opened = self._post(client, 'edit_lesson', {'lesson_id': lesson.id})
        self.assertEqual(opened.status_code, 200)
        self.assertIn('name="scheduled_at"', opened.get_json()['html'])
        self.assertNotIn('<script', opened.get_json()['html'])

        edited = self._post(client, 'edit_lesson', {
            'lesson_id': lesson.id,
            '_submit': True,
            'scheduled_at': '2026-11-27T12:30',
            'duration_hours': 1.5,
            'is_trial': False,
        })
        self.assertEqual(edited.status_code, 200, edited.get_data(as_text=True))
        self.assertTrue(edited.get_json()['success'])
        stored = Lesson.query.get(lesson.id)
        self.assertEqual(stored.scheduled_at, datetime(2026, 11, 27, 12, 30))
        self.assertEqual(stored.duration_hours, Decimal('1.50'))

        moved = self._post(client, 'move_lesson', {
            'lesson_id': lesson.id,
            '_submit': True,
            'new_time': '2026-11-28T09:00',
            'reason': 'Ученик попросил другой час',
        })
        self.assertEqual(moved.status_code, 200, moved.get_data(as_text=True))
        self.assertEqual(Lesson.query.get(lesson.id).scheduled_at, datetime(2026, 11, 28, 9, 0))

        short = self._post(client, 'close_lesson', {
            'lesson_id': lesson.id,
            '_submit': True,
            'outcome': 'CUSTOM',
            'comment': 'коротко',
        })
        self.assertEqual(short.status_code, 400)
        self.assertIsNone(Lesson.query.get(lesson.id).outcome)

        closed = self._post(client, 'close_lesson', {
            'lesson_id': lesson.id,
            '_submit': True,
            'outcome': 'CONDUCTED',
            'comment': '',
        })
        self.assertEqual(closed.status_code, 200, closed.get_data(as_text=True))
        self.assertEqual(Lesson.query.get(lesson.id).outcome, LessonOutcome.CONDUCTED.value)

    def test_create_uses_selected_slot_and_blocks_foreign_manager(self):
        _, manager, _, student, ss, _ = self._bundle()
        _, other, _, foreign_student, foreign_ss, foreign_lesson = self._bundle(
            'other@test.local', 'other-tutor@test.local',
        )
        client = APP.test_client()
        self._login(client, manager)

        form = self._post(client, 'add_lesson', {
            'student_id': student.id,
            'date': '2026-11-27',
            'time': '00:00',
        })
        html = form.get_json()['html']
        self.assertIn('value="2026-11-27"', html)
        self.assertIn('value="00:00"', html)
        self.assertIn(student.full_name, html)
        self.assertNotIn(foreign_student.full_name, html)

        created = self._post(client, 'add_lesson', {
            '_submit': True,
            'student_subject_id': ss.id,
            'date': '2026-11-27',
            'time': '00:00',
            'duration_hours': 1,
            'is_trial': False,
        })
        self.assertEqual(created.status_code, 200, created.get_data(as_text=True))
        new_id = created.get_json()['lesson_id']
        self.assertEqual(Lesson.query.get(new_id).scheduled_at, datetime(2026, 11, 27, 0, 0))

        denied = self._post(client, 'add_lesson', {
            '_submit': True,
            'student_subject_id': foreign_ss.id,
            'date': '2026-11-27',
            'time': '15:00',
            'duration_hours': 1,
        })
        self.assertEqual(denied.status_code, 403)
        self.assertFalse(denied.get_json().get('success'))

        stolen = self._post(client, 'cancel_lesson', {
            'lesson_id': foreign_lesson.id,
            '_submit': True,
            'reason': 'Чужое занятие менеджера',
        })
        self.assertEqual(stolen.status_code, 403)
        self.assertIsNone(Lesson.query.get(foreign_lesson.id).outcome)
        self.assertNotEqual(other.id, manager.id)

    def test_tutor_cannot_change_another_tutors_lesson(self):
        _, _, _, _, _, lesson = self._bundle()
        stranger = self._user(Role.TUTOR.value, 'stranger@test.local')
        db.session.commit()
        client = APP.test_client()
        self._login(client, stranger)
        response = self._post(client, 'move_lesson', {
            'lesson_id': lesson.id,
            '_submit': True,
            'new_time': '2026-12-01T11:00',
            'reason': 'Попытка чужого переноса',
        })
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Lesson.query.get(lesson.id).scheduled_at, datetime(2026, 11, 27, 10, 0))

    def test_menu_script_is_included_once_and_knows_empty_cells(self):
        root = os.path.dirname(os.path.dirname(__file__))

        def _read(path):
            with open(path, encoding='utf-8') as handle:
                return handle.read()

        tasks = _read(os.path.join(root, 'app', 'templates', 'tasks', 'list.html'))
        base = _read(os.path.join(root, 'app', 'templates', 'base.html'))
        script = _read(os.path.join(root, 'app', 'static', 'js', 'pkm-menu.js'))
        close = _read(os.path.join(root, 'app', 'templates', 'pkm', 'modals', 'close_lesson.html'))
        self.assertEqual(base.count('pkm-menu.js'), 1)
        self.assertNotIn('pkm-menu.js', tasks)
        self.assertIn('.hrcell', script)
        self.assertIn('openAddLesson', script)
        self.assertIn('checkValidity', script)
        self.assertNotIn('<script', close)
        self.assertNotIn('[data-cal-add]', script)


if __name__ == '__main__':
    unittest.main()
