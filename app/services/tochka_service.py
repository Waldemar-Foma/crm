from app import db
from app.models.tochka_transaction import TochkaTransaction
from app.models.client_wallet import ClientWallet
from app.models.student import Student
from app.models.lesson import Lesson
from app.models.tutor_wallet import TutorWallet
from app.models.enums import (
    TochkaOperationType, TochkaPaymentStatus,
    StudentStatus, PayoutStatus
)
from app.services.balance_service import BalanceService
from datetime import datetime, timedelta
from decimal import Decimal
import uuid
import requests
import logging
from flask import current_app


logger = logging.getLogger(__name__)


class TochkaService:
    PAYMENT_TTL_DAYS = 3
    MIN_AMOUNT = Decimal('500.00')

    # ============================================================
    # КОНФИГУРАЦИЯ (sandbox vs prod)
    # ============================================================
    @staticmethod
    def _get_config():
        """Возвращает актуальные настройки Точки с учётом песочницы."""
        sandbox = current_app.config.get('TOCHKA_SANDBOX', False)

        if sandbox:
            return {
                'base_url': 'https://enter.tochka.com/sandbox/v2',
                'token': 'sandbox.jwt.token',
                'merchant_id': '200000000001097',
                'is_sandbox': True,
            }

        return {
            'base_url': current_app.config.get('TOCHKA_API_URL', 'https://enter.tochka.com/uapi'),
            'token': current_app.config.get('TOCHKA_JWT_TOKEN', ''),
            'merchant_id': current_app.config.get('TOCHKA_MERCHANT_ID', ''),
            'is_sandbox': False,
        }

    @staticmethod
    def _headers():
        cfg = TochkaService._get_config()
        return {
            'Authorization': f'Bearer {cfg["token"]}',
            'Content-Type': 'application/json',
        }

    # ============================================================
    # 1. Создание платёжной ссылки
    # ============================================================
    @staticmethod
    def create_payment_link(
        student_id: int,
        amount: Decimal,
        operation_type: str = TochkaOperationType.REPLENISHMENT.value
    ) -> TochkaTransaction:
        """Создаёт платёжную ссылку через API Точка Банка (или песочницу)."""
        if amount < TochkaService.MIN_AMOUNT:
            raise ValueError(f'Минимальная сумма пополнения: {TochkaService.MIN_AMOUNT} ₽')

        student = Student.query.get(student_id)
        if not student:
            raise ValueError('Ученик не найден')

        cfg = TochkaService._get_config()

        # --- В ПЕСОЧНИЦЕ: API не вызываем, генерируем фейковую ссылку ---
        if cfg['is_sandbox']:
            payment_id = f'sandbox_{student_id}_{uuid.uuid4().hex[:12]}'
            payment_link = f'https://sandbox.tochka.com/pay/{payment_id}'
            logger.info(f'[SANDBOX] Payment link created: {payment_link}')
        else:
            # --- В БОЕВОМ РЕЖИМЕ: реальный вызов API ---
            payload = {
                'customerCode': cfg['merchant_id'],
                'amount': float(amount),
                'purpose': 'Пополнение баланса',
                'paymentMode': ['card', 'sbp'],
                'redirectUrl': 'https://your-app.ru/payment/success',
                'failRedirectUrl': 'https://your-app.ru/payment/fail',
            }

            url = f'{cfg["base_url"]}/acquiring/v1.0/payments'

            try:
                resp = requests.post(
                    url,
                    json=payload,
                    headers=TochkaService._headers(),
                    timeout=30
                )
                resp.raise_for_status()
                data = resp.json()
                payment_id = data['paymentId']
                payment_link = data['paymentLink']
            except requests.RequestException as e:
                logger.error(f'Tochka API error: {e}')
                raise ValueError(f'Ошибка создания платежа: {e}')

        # --- Сохраняем транзакцию ---
        transaction = TochkaTransaction(
            student_id=student_id,
            amount=Decimal(str(amount)),
            operation_type=operation_type,
            payment_link=payment_link,
            payment_id=payment_id,
            status=TochkaPaymentStatus.PENDING.value,
            expires_at=datetime.utcnow() + timedelta(days=TochkaService.PAYMENT_TTL_DAYS)
        )
        db.session.add(transaction)
        db.session.flush()
        return transaction

    # ============================================================
    # 2. Создание счёта репетитором (высокоуровневый метод)
    # ============================================================
    @staticmethod
    def create_invoice_for_student(
        student_id: int,
        tutor_id: int,
        force_new: bool = False,
    ) -> dict:
        """
        Создаёт счёт на оплату задолженности ученика перед репетитором.

        Логика:
            1. Считаем текущий долг (get_student_debt).
            2. Если долг == 0 → ошибка.
            3. Ищем живую PENDING-транзакцию (get_pending_invoice).
            4. Если есть и сумма совпадает и не force_new → возвращаем её.
            5. Если есть, но сумма не совпадает, ИЛИ force_new=True:
               → старую помечаем EXPIRED, создаём новую.
            6. Если PENDING нет → создаём новую.

        Returns:
            {
                'transaction_id': int,
                'payment_link': str,
                'payment_id': str,
                'amount': int,
                'expires_at': str (ISO),
                'debt': { ... get_student_debt ... },
                'is_new': bool,           # True, если создали новую
                'old_amount': int|None,   # если пересоздавали — старая сумма
            }
        """
        student = Student.query.get(student_id)
        if not student:
            raise ValueError('Ученик не найден')

        # 1. Считаем долг
        debt = BalanceService.get_student_debt(student_id, tutor_id)
        if debt['amount'] <= 0:
            raise ValueError('У ученика нет задолженности перед вами')

        debt_amount = Decimal(str(debt['amount']))
        if debt_amount < TochkaService.MIN_AMOUNT:
            raise ValueError(
                f'Минимальная сумма счёта: {TochkaService.MIN_AMOUNT} ₽. '
                f'Текущая задолженность: {debt_amount} ₽'
            )

        # 2. Ищем существующую PENDING
        pending = BalanceService.get_pending_invoice(student_id)

        if pending and not force_new:
            pending_amount = Decimal(str(pending.amount or 0))
            if pending_amount == debt_amount:
                # Сумма совпадает — возвращаем существующую
                return {
                    'transaction_id': pending.id,
                    'payment_link': pending.payment_link,
                    'payment_id': pending.payment_id,
                    'amount': int(pending_amount),
                    'expires_at': pending.expires_at.isoformat()
                        if pending.expires_at else None,
                    'debt': debt,
                    'is_new': False,
                    'old_amount': None,
                }

        # 3. Если есть pending, но не совпадает, ИЛИ force_new → гасим старую
        old_amount = None
        if pending and (force_new or Decimal(str(pending.amount or 0)) != debt_amount):
            old_amount = int(pending.amount or 0)
            pending.status = TochkaPaymentStatus.EXPIRED.value
            db.session.flush()

        # 4. Создаём новую
        transaction = TochkaService.create_payment_link(
            student_id=student_id,
            amount=debt_amount,
            operation_type=TochkaOperationType.REPLENISHMENT.value,
        )
        db.session.flush()

        return {
            'transaction_id': transaction.id,
            'payment_link': transaction.payment_link,
            'payment_id': transaction.payment_id,
            'amount': int(debt_amount),
            'expires_at': transaction.expires_at.isoformat()
                if transaction.expires_at else None,
            'debt': debt,
            'is_new': True,
            'old_amount': old_amount,
        }

    # ============================================================
    # 3. Обработка вебхука от Точки
    # ============================================================
    @staticmethod
    def handle_webhook(data: dict) -> dict:
        """
        Обработка вебхука от Точки Банка.

        Ожидаемые поля:
            - payment_id (str)
            - status ('PAID' | 'FAILED' | 'EXPIRED')

        Идемпотентно: если транзакция уже PAID, повторный вызов
        не зачислит деньги дважды.

        При статусе PAID:
            1. Находим TochkaTransaction по payment_id.
            2. Если уже PAID — возвращаем {'status': 'already_paid'}.
            3. Помечаем PAID, paid_at=now.
            4. ClientWallet.balance += amount.
            5. apply_payment_to_lessons() — списываем за уроки FIFO.
            6. Возвращаем отчёт.

        При FAILED/EXPIRED — просто помечаем статус.
        """
        payment_id = data.get('payment_id')
        status = data.get('status')

        if not payment_id:
            raise ValueError('payment_id не указан')

        if status not in (
            TochkaPaymentStatus.PAID.value,
            TochkaPaymentStatus.FAILED.value,
            TochkaPaymentStatus.EXPIRED.value,
        ):
            raise ValueError(f'Неизвестный статус: {status}')

        txn = TochkaTransaction.query.filter_by(payment_id=payment_id).first()
        if not txn:
            raise ValueError(f'Транзакция с payment_id={payment_id} не найдена')

        # --- идемпотентность ---
        if txn.status == TochkaPaymentStatus.PAID.value:
            logger.info(f'Tochka webhook: txn {payment_id} already PAID, skip')
            return {
                'status': 'already_paid',
                'transaction_id': txn.id,
            }

        # --- FAILED / EXPIRED ---
        if status != TochkaPaymentStatus.PAID.value:
            txn.status = status
            db.session.flush()
            logger.info(f'Tochka webhook: txn {payment_id} → {status}')
            return {
                'status': status,
                'transaction_id': txn.id,
            }

        # --- PAID ---
        txn.status = TochkaPaymentStatus.PAID.value
        txn.paid_at = datetime.utcnow()

        amount = Decimal(str(txn.amount or 0))

        # 1. Пополняем баланс
        BalanceService.top_up_client_wallet(txn.student_id, amount)

        # 2. Списываем за уроки (FIFO) — по ВСЕМ репетиторам ученика
        apply_result = BalanceService.apply_payment_to_lessons(
            student_id=txn.student_id,
            tutor_id=None,
        )

        db.session.flush()

        logger.info(
            f'Tochka webhook PAID: txn={txn.id}, '
            f'+{amount} ₽ → student #{txn.student_id}, '
            f'pog {apply_result["lessons_paid"]} lessons, '
            f'spent {apply_result["total_spent"]} ₽'
        )

        return {
            'status': 'paid',
            'transaction_id': txn.id,
            'student_id': txn.student_id,
            'amount': float(amount),
            'lessons_paid': apply_result['lessons_paid'],
            'total_spent': apply_result['total_spent'],
            'remaining_balance': apply_result['remaining_balance'],
            'tutor_credits': apply_result['tutor_credits'],
        }

    # ============================================================
    # 4. Симуляция оплаты (для песочницы / отладки)
    # ============================================================
    @staticmethod
    def simulate_payment(transaction_id: int) -> dict:
        """
        Симулирует успешную оплату PENDING-транзакции.
        Работает ТОЛЬКО если TOCHKA_SANDBOX=true.

        Используется в эмуляторе и для отладки.
        """
        cfg = TochkaService._get_config()
        if not cfg['is_sandbox']:
            raise ValueError(
                'Симуляция оплаты доступна только в песочнице. '
                'Установите TOCHKA_SANDBOX=true в .env'
            )

        txn = TochkaTransaction.query.get(transaction_id)
        if not txn:
            raise ValueError(f'Транзакция #{transaction_id} не найдена')

        if txn.status != TochkaPaymentStatus.PENDING.value:
            raise ValueError(
                f'Транзакция #{transaction_id} уже в статусе {txn.status}. '
                f'Симуляция возможна только для PENDING.'
            )

        return TochkaService.handle_webhook({
            'payment_id': txn.payment_id,
            'status': TochkaPaymentStatus.PAID.value,
        })
