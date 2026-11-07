from app import db
from app.models.student import Student, StudentSubject
from app.models.client_wallet import ClientWallet
from app.models.tutor_wallet import TutorWallet
from app.models.lead import Lead
from app.models.enums import StudentStatus, LessonOutcome, PayoutStatus, TochkaPaymentStatus
from app.services.rate_service import RateService
from decimal import Decimal
from datetime import datetime


class BalanceService:
    """
    Управление балансами:
    - ClientWallet (рублёвый баланс клиента)
    - TutorWallet (заморозка/доступно у репетитора)
    - StudentSubject (снимок ставки и цены)
    """

    # ============================================================
    # Создание ClientWallet
    # ============================================================
    @staticmethod
    def create_client_wallet(student_id: int) -> ClientWallet:
        """Создаёт ClientWallet с нулевым балансом."""
        wallet = ClientWallet.query.filter_by(student_id=student_id).first()
        if wallet:
            return wallet

        wallet = ClientWallet(
            student_id=student_id,
            balance=Decimal('0.00')
        )
        db.session.add(wallet)
        db.session.flush()
        return wallet

    # ============================================================
    # Создание TutorWallet
    # ============================================================
    @staticmethod
    def create_tutor_wallet(tutor_id: int) -> TutorWallet:
        """Создаёт TutorWallet с нулевыми балансами."""
        wallet = TutorWallet.query.filter_by(tutor_id=tutor_id).first()
        if wallet:
            return wallet

        wallet = TutorWallet(
            tutor_id=tutor_id,
            frozen_balance=0,
            available_balance=0,
            total_withdrawn=0
        )
        db.session.add(wallet)
        db.session.flush()
        return wallet

    # ============================================================
    # Создание StudentSubject
    # ============================================================
    @staticmethod
    def create_student_subject(
        student_id: int,
        subject_id: int,
        tutor_id: int,
        work_type: str,
        client_price: int
    ) -> StudentSubject:
        """
        Создаёт StudentSubject со снимком ставки репетитора.
        """
        tutor_rate = RateService.get_rate(tutor_id, work_type, subject_id)
        if tutor_rate == 0:
            raise ValueError('У репетитора не настроена ставка для этого предмета')

        ss = StudentSubject(
            student_id=student_id,
            subject_id=subject_id,
            tutor_id=tutor_id,
            work_type=work_type,
            client_price=client_price,
            tutor_rate_snapshot=tutor_rate,
            spread=client_price - tutor_rate,
            is_active=True
        )
        db.session.add(ss)
        db.session.flush()
        return ss

    # ============================================================
    # Пополнение ClientWallet
    # ============================================================
    @staticmethod
    def top_up_client_wallet(student_id: int, amount: Decimal) -> ClientWallet:
        """Пополняет ClientWallet (вызывается из TochkaService)."""
        wallet = BalanceService.create_client_wallet(student_id)
        wallet.balance = (wallet.balance or Decimal('0.00')) + Decimal(str(amount))
        db.session.flush()
        return wallet

    # ============================================================
    # Начисление репетитору (заморозка)
    # ============================================================
    @staticmethod
    def credit_tutor_frozen(tutor_id: int, amount: int) -> TutorWallet:
        """Начисляет репетитору в frozen_balance."""
        wallet = BalanceService.create_tutor_wallet(tutor_id)
        wallet.frozen_balance = (wallet.frozen_balance or 0) + int(amount)
        db.session.flush()
        return wallet

    # ============================================================
    # Создание Student из Lead (конверсия)
    # ============================================================
    @staticmethod
    def create_student_from_lead(lead: Lead, manager_id: int) -> Student:
        """
        Создаёт Student + ClientWallet + StudentSubject из заявки.
        Пробный урок связывается со студентом, guest_code сбрасывается.
        """
        if lead.student:
            raise ValueError('Заявка уже сконвертирована')

        if lead.trial_status != 'TRIAL_CONDUCTED':
            raise ValueError('Требуется проведённое пробное')

        if lead.outcome != 'AGREED':
            raise ValueError('Требуется итог "Согласились"')

        if not lead.is_fixed:
            raise ValueError('Заявка не зафиксирована')

        # 1. Student
        student = Student(
            full_name=lead.student_name,
            phone=lead.student_phone,
            messenger=lead.student_messenger,
            manager_id=manager_id,
            lead_id=lead.id,
            status=StudentStatus.NEW.value,
            source='LEAD',
            parent_name=lead.parent_name,
            parent_phone=lead.parent_phone,
            parent_messenger=lead.parent_messenger,
            who_pays=lead.who_pays
        )
        db.session.add(student)
        db.session.flush()

        # 2. ClientWallet
        BalanceService.create_client_wallet(student.id)

        # 3. StudentSubject
        ss = BalanceService.create_student_subject(
            student_id=student.id,
            subject_id=lead.subject_id,
            tutor_id=lead.tutor_id,
            work_type=lead.work_type,
            client_price=lead.client_price
        )

        # 4. Генерируем семейный код
        student.generate_family_code(ttl_days=14)

        # 5. Связываем пробный урок
        from app.models.lesson import Lesson
        trial_lessons = Lesson.query.filter_by(
            lead_id=lead.id,
            is_trial=True
        ).all()

        for lesson in trial_lessons:
            lesson.student_id = student.id
            lesson.student_subject_id = ss.id
            lesson.guest_code = None  # аннулируем

        db.session.flush()
        return student

    # ============================================================
    # ЗАДОЛЖЕННОСТЬ И СЧЕТА
    # ============================================================
    @staticmethod
    def get_student_debt(student_id: int, tutor_id: int) -> dict:
        """
        Считает задолженность ученика перед конкретным репетитором.

        Задолженность = сумма (client_price * duration_hours)
        по урокам, которые:
            - проведены (CONDUCTED / CHARGED)
            - не оплачены (is_paid = False)
            - не откачены (is_rolled_back = False)
            - принадлежат этому репетитору

        Returns:
            {
                'amount': int,          # сумма в рублях
                'lessons_count': int,   # сколько уроков
                'lessons': [ {...} ],   # детали по каждому уроку
            }
        """
        from app.models import Lesson

        lessons = Lesson.query.filter(
            Lesson.student_id == student_id,
            Lesson.tutor_id == tutor_id,
            Lesson.is_paid == False,
            Lesson.outcome.in_([
                LessonOutcome.CONDUCTED.value,
                LessonOutcome.CHARGED.value,
            ]),
            Lesson.is_rolled_back == False,
        ).order_by(Lesson.scheduled_at.asc()).all()

        total = 0
        detail = []
        for l in lessons:
            if not l.student_subject:
                continue
            price = int(l.student_subject.client_price) * float(l.duration_hours)
            total += int(round(price))
            detail.append({
                'lesson_id': l.id,
                'date': l.scheduled_at.strftime('%d.%m.%Y'),
                'subject': l.student_subject.subject.full_name
                    if l.student_subject.subject else '—',
                'hours': float(l.duration_hours),
                'client_price': int(l.student_subject.client_price),
                'amount': int(round(price)),
            })

        return {
            'amount': total,
            'lessons_count': len(detail),
            'lessons': detail,
        }

    @staticmethod
    def get_pending_invoice(student_id: int):
        """
        Возвращает активную PENDING-транзакцию Точки для ученика, если есть.
        Проверяет, что TTL ещё не истёк.
        """
        from app.models import TochkaTransaction

        txn = TochkaTransaction.query.filter(
            TochkaTransaction.student_id == student_id,
            TochkaTransaction.status == TochkaPaymentStatus.PENDING.value,
            TochkaTransaction.expires_at > datetime.utcnow(),
        ).order_by(TochkaTransaction.created_at.desc()).first()

        return txn

    # ============================================================
    # СПИСАНИЕ ДЕНЕГ ЗА УРОКИ (FIFO)
    # ============================================================
    @staticmethod
    def apply_payment_to_lessons(student_id: int, tutor_id: int = None) -> dict:
        """
        Списывает деньги с ClientWallet за неоплаченные уроки ученика (FIFO).

        Логика (аналог qt_emulator):
            1. Идём по неоплаченным урокам от старых к новым.
            2. Для каждого: если хватает баланса — списываем,
               is_paid=True, payout_status=FROZEN,
               tutor_earned_rub = tutor_rate_snapshot * duration_hours,
               TutorWallet.frozen_balance += earned.

        Если tutor_id=None — обрабатываются ВСЕ уроки ученика (все репетиторы).
        Если tutor_id задан — только уроки этого репетитора.

        Returns:
            {
                'lessons_paid': int,   # сколько уроков погашено
                'total_spent': int,    # сколько рублей списано
                'remaining_balance': int,
                'tutor_credits': [ {'tutor_id', 'amount'} ],  # кому и сколько зачислено в frozen
            }
        """
        from app.models import Lesson

        wallet = BalanceService.create_client_wallet(student_id)
        balance = Decimal(str(wallet.balance or '0.00'))

        query = Lesson.query.filter(
            Lesson.student_id == student_id,
            Lesson.is_paid == False,
            Lesson.outcome.in_([
                LessonOutcome.CONDUCTED.value,
                LessonOutcome.CHARGED.value,
            ]),
            Lesson.is_rolled_back == False,
        )
        if tutor_id:
            query = query.filter(Lesson.tutor_id == tutor_id)

        lessons = query.order_by(Lesson.scheduled_at.asc()).all()

        paid_count = 0
        total_spent = 0
        tutor_credits = {}

        for lesson in lessons:
            if not lesson.student_subject:
                continue

            price = Decimal(str(lesson.student_subject.client_price)) \
                * Decimal(str(lesson.duration_hours))
            price = Decimal(int(round(price)))  # округляем до рубля

            if balance < price:
                # не хватает на этот урок — прерываемся (FIFO)
                break

            # --- списываем с баланса ---
            balance -= price

            # --- закрываем урок ---
            lesson.is_paid = True
            lesson.paid_at = datetime.utcnow()
            lesson.payout_status = PayoutStatus.FROZEN.value

            earned = int(
                Decimal(str(lesson.student_subject.tutor_rate_snapshot))
                * Decimal(str(lesson.duration_hours))
            )
            earned = int(round(earned))
            lesson.tutor_earned_rub = earned

            # --- начисляем репетитору в frozen ---
            if earned > 0:
                tw = BalanceService.create_tutor_wallet(lesson.tutor_id)
                tw.frozen_balance = (tw.frozen_balance or 0) + earned
                tutor_credits[lesson.tutor_id] = \
                    tutor_credits.get(lesson.tutor_id, 0) + earned

            paid_count += 1
            total_spent += int(price)

        # --- фиксируем новый баланс ---
        wallet.balance = balance
        db.session.flush()

        return {
            'lessons_paid': paid_count,
            'total_spent': total_spent,
            'remaining_balance': int(balance),
            'tutor_credits': [
                {'tutor_id': tid, 'amount': amt}
                for tid, amt in tutor_credits.items()
            ],
        }