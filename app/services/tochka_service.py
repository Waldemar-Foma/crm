from app import db
from app.models.tochka_transaction import TochkaTransaction
from app.models.invoice import Invoice, InvoiceItem
from app.models.student import Student
from app.models.enums import (
    TochkaOperationType, TochkaPaymentStatus, InvoiceStatus,
)
from app.services.balance_service import BalanceService
from app.services.dds_schema import ensure_dds_schema
from datetime import datetime, timedelta
from decimal import Decimal
import hashlib
import json
import uuid
import requests
import logging
from sqlalchemy.exc import IntegrityError
from urllib.parse import urlencode
from flask import current_app


logger = logging.getLogger(__name__)

TOCHKA_JWK_URL = 'https://enter.tochka.com/doc/openapi/static/keys/public'
_JWK_CACHE = {'key': None, 'fetched_at': None}


class TochkaSignatureError(ValueError):
    """Подпись вебхука не подтверждена. Платёж подтверждать нельзя."""


class TochkaService:
    PAYMENT_TTL_DAYS = 3
    MIN_AMOUNT = Decimal('1.00')

    @staticmethod
    def _get_config():
        """Настройки Точки. В песочнице — тестовые креды из документации банка."""
        sandbox = current_app.config.get('TOCHKA_SANDBOX', False)
        verify_ssl = current_app.config.get('TOCHKA_SSL_VERIFY', True)

        if sandbox:
            return {
                'base_url': 'https://enter.tochka.com/sandbox/v2',
                'token': 'sandbox.jwt.token',
                'customer_code': '1234567ab',
                'merchant_id': '200000000001097',
                'account_id': '12345810901234567890/044525104',
                'is_sandbox': True,
                'verify_ssl': verify_ssl,
                'smart_link': (current_app.config.get('TOCHKA_SMART_LINK') or '').strip(),
            }

        account_id = current_app.config.get('TOCHKA_ACCOUNT_ID', '') or ''
        return {
            'base_url': current_app.config.get('TOCHKA_API_URL', 'https://enter.tochka.com/uapi').rstrip('/'),
            'token': current_app.config.get('TOCHKA_JWT_TOKEN', ''),
            'customer_code': current_app.config.get('TOCHKA_CUSTOMER_CODE', ''),
            'merchant_id': current_app.config.get('TOCHKA_MERCHANT_ID', ''),
            'account_id': account_id,
            'is_sandbox': False,
            'verify_ssl': verify_ssl,
            'smart_link': (current_app.config.get('TOCHKA_SMART_LINK') or '').strip(),
        }

    @staticmethod
    def _headers():
        cfg = TochkaService._get_config()
        return {
            'Authorization': f'Bearer {cfg["token"]}',
            'Content-Type': 'application/json',
        }

    @staticmethod
    def _post(path: str, data: dict) -> dict:
        cfg = TochkaService._get_config()
        if not cfg['token']:
            raise ValueError('Не задан токен Точки')
        url = f'{cfg["base_url"]}/{path.lstrip("/")}'
        try:
            resp = requests.post(
                url,
                json={'Data': data},
                headers=TochkaService._headers(),
                timeout=30,
                verify=cfg['verify_ssl'],
            )
        except requests.RequestException as e:
            logger.error('Tochka API network error: %s', e)
            raise ValueError(f'Точка недоступна: {e}') from e

        try:
            body = resp.json()
        except ValueError:
            body = {'raw': resp.text[:500]}

        if not resp.ok:
            message = body.get('message') if isinstance(body, dict) else resp.text[:300]
            errors = body.get('Errors') if isinstance(body, dict) else None
            logger.error('Tochka API %s %s: %s', resp.status_code, path, body)
            raise ValueError(f'Точка вернула {resp.status_code}: {message or errors}')

        if isinstance(body, dict) and isinstance(body.get('Data'), dict):
            return body['Data']
        return body if isinstance(body, dict) else {}

    # ============================================================
    # 1. Платёжная ссылка с фискальным чеком
    # ============================================================
    @staticmethod
    def create_payment_link(
        student_id: int,
        amount: Decimal,
        operation_type: str = TochkaOperationType.REPLENISHMENT.value,
        purpose: str = None,
        lines: list = None,
        client_email: str = None,
        client_name: str = None,
    ) -> TochkaTransaction:
        """
        Создаёт ссылку через Create Payment Operation With Receipt.
        Сумму и состав считает вызывающий код. Репетитор рубли не передаёт.
        """
        ensure_dds_schema()

        if Decimal(str(amount)) < TochkaService.MIN_AMOUNT:
            raise ValueError(f'Минимальная сумма счёта: {TochkaService.MIN_AMOUNT} ₽')

        student = Student.query.get(student_id)
        if not student:
            raise ValueError('Ученик не найден')

        cfg = TochkaService._get_config()
        payment_link_id = f'crm{student_id}{uuid.uuid4().hex[:12]}'
        purpose = (purpose or 'Оплата занятий')[:140]
        amount_num = float(Decimal(str(amount)).quantize(Decimal('0.01')))

        items = []
        for line in lines or []:
            items.append({
                'name': str(line.get('subject') or 'Занятие')[:128],
                'amount': float(line.get('amount') or 0),
                'quantity': float(line.get('hours') or 1),
                'vatType': 'none',
                'paymentMethod': 'full_payment',
                'paymentObject': 'service',
                'measure': 'ч.',
            })
        if not items:
            items.append({
                'name': purpose[:128],
                'amount': amount_num,
                'quantity': 1,
                'vatType': 'none',
                'paymentMethod': 'full_payment',
                'paymentObject': 'service',
            })

        email = client_email or student.email or ''
        smart_link = cfg.get('smart_link') or ''
        if not smart_link and ('@' not in email or '.' not in email.split('@', 1)[-1]):
            raise ValueError(
                'Для чека нужен настоящий email клиента: в адресе должна быть точка после @'
            )
        payload = {
            'customerCode': cfg['customer_code'],
            'merchantId': cfg['merchant_id'],
            'amount': amount_num,
            'purpose': purpose,
            'paymentMode': ['card', 'sbp'],
            'paymentLinkId': payment_link_id,
            'ttl': TochkaService.PAYMENT_TTL_DAYS * 24 * 60,
            'Client': {
                'name': (client_name or student.full_name or 'Клиент')[:100],
                'email': email,
            },
            'Items': items,
            'taxSystemCode': 'usn_income',
        }

        bank_operation_id = ''
        receipt_status = 'requested'
        if smart_link:
            # Умная ссылка статична. Каждый счёт отличается суммой, назначением и номером заказа.
            query = urlencode({
                'amount': f'{amount_num:.2f}',
                'purpose': purpose,
                'paymentLinkId': payment_link_id,
            })
            joiner = '&' if '?' in smart_link else '?'
            payment_link = f'{smart_link}{joiner}{query}'
            receipt_status = 'smart_link'
        else:
            data = TochkaService._post('acquiring/v1.0/payments_with_receipt', payload)
            payment_link = data.get('paymentLink') or ''
            bank_operation_id = data.get('operationId') or ''
            if not payment_link:
                raise ValueError('Точка не вернула платёжную ссылку')

        transaction = TochkaTransaction(
            student_id=student_id,
            amount=Decimal(str(amount)),
            operation_type=operation_type,
            payment_link=payment_link,
            payment_id=payment_link_id,
            bank_operation_id=bank_operation_id or None,
            status=TochkaPaymentStatus.PENDING.value,
            expires_at=datetime.utcnow() + timedelta(days=TochkaService.PAYMENT_TTL_DAYS),
            line_items=json.dumps(lines or [], ensure_ascii=False),
            purpose=purpose,
            receipt_status=receipt_status,
        )
        db.session.add(transaction)
        db.session.flush()
        logger.info(
            'Tochka link %s operation=%s sandbox=%s',
            payment_link_id, bank_operation_id, cfg['is_sandbox'],
        )
        return transaction

    @staticmethod
    def create_invoice_from_hours(
        student_id: int,
        tutor_id: int,
        items: list,
        force_new: bool = False,
    ) -> dict:
        """Репетитор передаёт только часы по предметам. Сумму считает CRM и касса Точки."""
        ensure_dds_schema()
        student = Student.query.get(student_id)
        if not student:
            raise ValueError('Ученик не найден')

        quote = BalanceService.quote_hours(student_id, tutor_id, items)
        debt_amount = Decimal(str(quote['total_amount']))

        pending = BalanceService.get_pending_invoice(student_id)
        if pending and not force_new and Decimal(str(pending.amount or 0)) == debt_amount:
            return TochkaService._invoice_payload(pending, quote, is_new=False, old_amount=None)

        old_amount = None
        if pending and (force_new or Decimal(str(pending.amount or 0)) != debt_amount):
            old_amount = int(pending.amount or 0)
            pending.status = TochkaPaymentStatus.EXPIRED.value
            old_invoice = Invoice.query.filter_by(payment_id=pending.payment_id).first()
            if old_invoice and old_invoice.status == InvoiceStatus.CREATED.value:
                old_invoice.status = InvoiceStatus.REISSUED.value
            db.session.flush()

        subject_bits = [
            f"{line['subject']} — {line['hours']:g} ч"
            for line in quote['lines']
        ]
        purpose = 'Оплата занятий: ' + '; '.join(subject_bits)
        transaction = TochkaService.create_payment_link(
            student_id=student_id,
            amount=debt_amount,
            operation_type=TochkaOperationType.LESSON_PAYMENT.value,
            purpose=purpose,
            lines=quote['lines'],
            client_email=student.email,
            client_name=student.full_name,
        )

        invoice = Invoice(
            student_id=student_id,
            tutor_id=tutor_id,
            status=InvoiceStatus.CREATED.value,
            total_hours=Decimal(str(quote['total_hours'])),
            total_amount=quote['total_amount'],
            payment_url=transaction.payment_link,
            payment_id=transaction.payment_id,
            expires_at=transaction.expires_at,
        )
        db.session.add(invoice)
        db.session.flush()
        for line in quote['lines']:
            db.session.add(InvoiceItem(
                invoice_id=invoice.id,
                student_subject_id=line['student_subject_id'],
                hours=Decimal(str(line['hours'])),
                price_per_hour=line['price_per_hour'],
            ))
        db.session.flush()
        return TochkaService._invoice_payload(transaction, quote, is_new=True, old_amount=old_amount)

    @staticmethod
    def create_invoice_for_student(student_id: int, tutor_id: int, force_new: bool = False) -> dict:
        """Счёт на все проведённые и ещё не оплаченные часы репетитора."""
        subjects = BalanceService.billable_subjects(student_id, tutor_id)
        if not subjects:
            raise ValueError('У ученика нет проведённых неоплаченных часов')
        items = [
            {'student_subject_id': row['student_subject_id'], 'hours': row['hours']}
            for row in subjects
        ]
        return TochkaService.create_invoice_from_hours(
            student_id, tutor_id, items, force_new=force_new
        )

    @staticmethod
    def _invoice_payload(transaction, quote, is_new: bool, old_amount) -> dict:
        return {
            'transaction_id': transaction.id,
            'payment_link': transaction.payment_link,
            'payment_id': transaction.payment_id,
            'amount': int(Decimal(str(transaction.amount or 0))),
            'hours': quote.get('total_hours'),
            'lines': [
                {'subject': line['subject'], 'hours': line['hours']}
                for line in quote.get('lines', [])
            ],
            'expires_at': transaction.expires_at.isoformat() if transaction.expires_at else None,
            'is_new': is_new,
            'old_amount': old_amount,
            'sandbox': TochkaService._get_config()['is_sandbox'],
        }

    # ============================================================
    # 2. Вебхук эквайринга
    # ============================================================
    @staticmethod
    def _money(value) -> Decimal:
        return Decimal(str(value)).quantize(Decimal('0.01'))

    @staticmethod
    def _load_tochka_jwk(force: bool = False) -> dict:
        """Публичный JWK Точки. В тестах можно задать TOCHKA_WEBHOOK_JWK."""
        override = current_app.config.get('TOCHKA_WEBHOOK_JWK') or ''
        if override:
            parsed = json.loads(override) if isinstance(override, str) else override
            if not isinstance(parsed, dict) or not parsed.get('n') or not parsed.get('e'):
                raise TochkaSignatureError('TOCHKA_WEBHOOK_JWK не является ключом Точки')
            return parsed

        from datetime import timedelta
        cached = _JWK_CACHE.get('key')
        fetched = _JWK_CACHE.get('fetched_at')
        if cached and fetched and not force and datetime.utcnow() - fetched < timedelta(hours=6):
            return cached

        try:
            resp = requests.get(TOCHKA_JWK_URL, timeout=10)
            resp.raise_for_status()
            parsed = resp.json()
        except (requests.RequestException, ValueError) as e:
            if cached and not force:
                return cached
            raise TochkaSignatureError('Не удалось получить публичный ключ Точки') from e
        if not isinstance(parsed, dict) or not parsed.get('n') or not parsed.get('e'):
            raise TochkaSignatureError('Публичный ключ Точки имеет неожиданный формат')
        _JWK_CACHE['key'] = parsed
        _JWK_CACHE['fetched_at'] = datetime.utcnow()
        return parsed

    @staticmethod
    def verify_webhook_jwt(token: str) -> dict:
        """
        Проверяет JWT вебхука Точки алгоритмом RS256 публичным ключом банка.
        Документация: тело — строка JWT, Content-Type: text/plain.
        Ключ: https://enter.tochka.com/doc/openapi/static/keys/public
        """
        import jwt
        from jwt.algorithms import RSAAlgorithm

        token = (token or '').strip().strip('"')
        if token.count('.') != 2:
            raise TochkaSignatureError('Тело вебхука не является JWT')

        last_error = None
        for force in (False, True):
            jwk = TochkaService._load_tochka_jwk(force=force)
            try:
                public_key = RSAAlgorithm.from_jwk(json.dumps(jwk))
                return jwt.decode(
                    token,
                    public_key,
                    algorithms=['RS256'],
                    options={
                        'verify_aud': False,
                        'verify_exp': False,
                        'verify_iat': False,
                        'verify_nbf': False,
                    },
                )
            except jwt.InvalidSignatureError as e:
                last_error = e
                if force:
                    break
            except jwt.PyJWTError as e:
                raise TochkaSignatureError('Подпись вебхука Точки не подтверждена') from e
        raise TochkaSignatureError('Подпись вебхука не совпадает с ключом Точки') from last_error

    @staticmethod
    def claims_to_payment(claims: dict) -> dict:
        """Поля acquiringInternetPayment после успешной проверки подписи."""
        if not isinstance(claims, dict):
            raise TochkaSignatureError('Пустое уведомление')
        status = (claims.get('status') or '').upper()
        mapped = {
            'APPROVED': TochkaPaymentStatus.PAID.value,
            'PAID': TochkaPaymentStatus.PAID.value,
            'AUTHORIZED': 'AUTHORIZED',
            'EXPIRED': TochkaPaymentStatus.EXPIRED.value,
            'FAILED': TochkaPaymentStatus.FAILED.value,
            'REJECTED': TochkaPaymentStatus.FAILED.value,
        }.get(status, status)
        return {
            'payment_id': claims.get('paymentLinkId') or claims.get('payment_id'),
            'operation_id': claims.get('operationId'),
            'status': mapped,
            'amount': claims.get('amount'),
            'webhook_type': claims.get('webhookType'),
            'raw_status': claims.get('status'),
            'customer_code': claims.get('customerCode'),
            'merchant_id': claims.get('merchantId'),
        }

    @staticmethod
    def _lock_transaction(payment_id: str = None, operation_id: str = None):
        by_payment = None
        by_operation = None
        if payment_id:
            by_payment = (
                TochkaTransaction.query.filter_by(payment_id=payment_id)
                .with_for_update()
                .first()
            )
        if operation_id:
            rows = (
                TochkaTransaction.query.filter_by(bank_operation_id=operation_id)
                .order_by(TochkaTransaction.created_at.desc())
                .with_for_update()
                .all()
            )
            pending = [row for row in rows if row.status == TochkaPaymentStatus.PENDING.value]
            pool = pending or rows
            if len(pool) > 1 and not by_payment:
                return 'ambiguous', None
            by_operation = pool[0] if pool else None
        if by_payment and by_operation and by_payment.id != by_operation.id:
            return 'mismatch', None
        return 'ok', by_payment or by_operation

    @staticmethod
    def _remember_event(payment_id, operation_id, status, amount, outcome) -> bool:
        """True, если событие уже обрабатывалось."""
        from app.models.tochka_transaction import TochkaWebhookEvent

        raw = f'{payment_id}|{operation_id}|{status}|{amount}'
        key = hashlib.sha256(raw.encode('utf-8')).hexdigest()
        if TochkaWebhookEvent.query.filter_by(event_key=key).first():
            return True
        db.session.add(TochkaWebhookEvent(
            event_key=key,
            payment_id=payment_id,
            operation_id=operation_id,
            status=status or '',
            amount=None if amount is None else str(amount),
            outcome=outcome,
        ))
        try:
            db.session.flush()
        except IntegrityError:
            db.session.rollback()
            return True
        return False

    @staticmethod
    def _parties_match(data: dict) -> bool:
        cfg = TochkaService._get_config()
        incoming_customer = data.get('customer_code')
        expected_customer = cfg.get('customer_code') or ''
        if incoming_customer and expected_customer and str(incoming_customer) != str(expected_customer):
            return False
        incoming_merchant = data.get('merchant_id')
        expected_merchant = cfg.get('merchant_id') or ''
        if incoming_merchant and expected_merchant and str(incoming_merchant) != str(expected_merchant):
            return False
        return True

    @staticmethod
    def handle_webhook(data: dict, *, verified: bool = False) -> dict:
        """
        Зачисляет оплату только после проверки подлинности.
        verified=True ставит только код, который уже проверил JWT, либо песочница.
        """
        if not verified:
            raise TochkaSignatureError(
                'Платёж не подтверждён: уведомление не прошло проверку подлинности'
            )
        ensure_dds_schema()
        payment_id = data.get('payment_id')
        operation_id = data.get('operation_id')
        status = data.get('status')
        webhook_type = data.get('webhook_type')

        if webhook_type and webhook_type != 'acquiringInternetPayment':
            return {'status': 'ignored', 'reason': 'unsupported_event'}

        if not TochkaService._parties_match(data):
            return {'status': 'rejected', 'reason': 'merchant_mismatch'}

        if status == 'AUTHORIZED':
            return {
                'status': 'authorized',
                'note': 'Деньги заморожены, списание ещё не подтверждено',
            }

        if status not in (
            TochkaPaymentStatus.PAID.value,
            TochkaPaymentStatus.FAILED.value,
            TochkaPaymentStatus.EXPIRED.value,
        ):
            return {'status': 'ignored', 'reason': f'unknown_status:{status}'}

        found, txn = TochkaService._lock_transaction(payment_id, operation_id)
        if found == 'ambiguous':
            return {'status': 'rejected', 'reason': 'ambiguous_operation'}
        if found == 'mismatch':
            return {'status': 'rejected', 'reason': 'payment_mismatch'}
        if not txn:
            return {'status': 'ignored', 'reason': 'transaction_not_found'}

        if payment_id and txn.payment_id and str(payment_id) != str(txn.payment_id):
            return {'status': 'rejected', 'reason': 'payment_mismatch'}

        if txn.status == TochkaPaymentStatus.PAID.value and status == TochkaPaymentStatus.PAID.value:
            TochkaService._remember_event(txn.payment_id, operation_id, status, data.get('amount'), 'already_paid')
            db.session.commit()
            return {'status': 'already_paid', 'transaction_id': txn.id}

        if status == TochkaPaymentStatus.PAID.value:
            if data.get('amount') is None:
                return {'status': 'rejected', 'reason': 'amount_missing'}
            try:
                same_amount = TochkaService._money(data.get('amount')) == TochkaService._money(txn.amount)
            except Exception:
                return {'status': 'rejected', 'reason': 'amount_invalid'}
            if not same_amount:
                TochkaService._remember_event(
                    txn.payment_id, operation_id, status, data.get('amount'), 'amount_mismatch'
                )
                db.session.commit()
                return {
                    'status': 'rejected',
                    'reason': 'amount_mismatch',
                    'transaction_id': txn.id,
                }
            if txn.status == TochkaPaymentStatus.PAID.value:
                return {'status': 'already_paid', 'transaction_id': txn.id}

        if status == TochkaPaymentStatus.PAID.value:
            invoice = Invoice.query.filter_by(payment_id=txn.payment_id).first()
            if invoice and TochkaService._money(invoice.total_amount) != TochkaService._money(txn.amount):
                TochkaService._remember_event(
                    txn.payment_id, operation_id, status, data.get('amount'), 'invoice_amount_mismatch'
                )
                db.session.commit()
                return {
                    'status': 'rejected',
                    'reason': 'invoice_amount_mismatch',
                    'transaction_id': txn.id,
                }

        if TochkaService._remember_event(txn.payment_id, operation_id, status, data.get('amount'), status):
            db.session.commit()
            if txn.status == TochkaPaymentStatus.PAID.value:
                return {'status': 'already_paid', 'transaction_id': txn.id}
            return {'status': 'duplicate', 'transaction_id': txn.id}

        if status != TochkaPaymentStatus.PAID.value:
            if txn.status != TochkaPaymentStatus.PAID.value:
                txn.status = status
                invoice = Invoice.query.filter_by(payment_id=txn.payment_id).first()
                if invoice and invoice.status == InvoiceStatus.CREATED.value:
                    invoice.status = InvoiceStatus.EXPIRED.value
            db.session.commit()
            return {'status': status, 'transaction_id': txn.id}

        txn.status = TochkaPaymentStatus.PAID.value
        txn.paid_at = datetime.utcnow()
        txn.receipt_status = 'fiscalized'

        try:
            lines = json.loads(txn.line_items or '[]')
        except ValueError:
            lines = []

        if lines:
            apply_result = BalanceService.settle_invoice_lines(txn.student_id, lines)
            apply_result['total_spent'] = int(Decimal(str(txn.amount or 0)))
            wallet = BalanceService.create_client_wallet(txn.student_id)
            apply_result['remaining_balance'] = int(Decimal(str(wallet.balance or 0)))
        else:
            amount = Decimal(str(txn.amount or 0))
            BalanceService.top_up_client_wallet(txn.student_id, amount)
            apply_result = BalanceService.apply_payment_to_lessons(txn.student_id, tutor_id=None)

        activated = BalanceService.activate_student_on_first_payment(txn.student_id)

        invoice = Invoice.query.filter_by(payment_id=txn.payment_id).first()
        if invoice:
            invoice.status = InvoiceStatus.PAID.value
            invoice.paid_at = txn.paid_at

        try:
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise
        TochkaService._notify_payment(txn, apply_result)

        return {
            'status': 'paid',
            'transaction_id': txn.id,
            'student_id': txn.student_id,
            'amount': float(txn.amount or 0),
            'lessons_paid': apply_result.get('lessons_paid', 0),
            'total_spent': apply_result.get('total_spent', 0),
            'remaining_balance': apply_result.get('remaining_balance', 0),
            'tutor_credits': apply_result.get('tutor_credits', []),
            'prepaid': apply_result.get('prepaid', []),
            'student_activated': activated,
        }

    @staticmethod
    def _notify_payment(txn: TochkaTransaction, apply_result: dict) -> None:
        from app.models.user import User
        from app.models.enums import Role
        from app.services.notification_service import NotificationService

        student_user = User.query.filter_by(
            student_id=txn.student_id,
            role=Role.STUDENT.value,
        ).first()
        if not student_user:
            return
        hours = 0
        try:
            lines = json.loads(txn.line_items or '[]')
        except ValueError:
            lines = []
        bits = []
        for line in lines:
            hours += float(line.get('hours') or 0)
            bits.append(f"{line.get('subject')} — {line.get('hours')} ч")
        detail = '; '.join(bits) if bits else f"занятий погашено: {apply_result.get('lessons_paid', 0)}"
        try:
            NotificationService.send(
                user_id=student_user.id,
                title='Оплата зачислена',
                message=f'Оплата прошла. {detail}. Чек сформирован кассой.',
                type='success',
                is_sticky=False,
            )
        except Exception:
            logger.exception('Не удалось отправить уведомление об оплате')

    @staticmethod
    def simulate_payment(transaction_id: int) -> dict:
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
            'amount': str(txn.amount),
            'webhook_type': 'acquiringInternetPayment',
        }, verified=True)

    # ============================================================
    # 3. Перевод с расчётного счёта ИП на номинальный счёт Консоли
    # ============================================================
    @staticmethod
    def create_nominal_topup(amount: int, purpose: str = None) -> dict:
        """
        Платёж на подпись (payment/v1.0/for-sign).
        Деньги уходят после подписи в интернет-банке по redirectURL.
        """
        cfg = TochkaService._get_config()
        account_id = cfg.get('account_id') or ''
        if '/' not in account_id:
            raise ValueError('TOCHKA_ACCOUNT_ID должен быть в виде счёт/БИК')
        account_code, bank_code = account_id.split('/', 1)
        nominal_account = current_app.config.get('CONSOLE_NOMINAL_ACCOUNT') or ''
        nominal_bik = current_app.config.get('CONSOLE_NOMINAL_BIK') or ''
        nominal_name = current_app.config.get('CONSOLE_NOMINAL_NAME') or ''
        if not (nominal_account and nominal_bik and nominal_name):
            return {
                'created': False,
                'reason': (
                    'Реквизиты номинального счёта не заданы. '
                    'Пополните его в кабинете Консоли: Профиль → Номинальный счёт.'
                ),
            }

        payload = {
            'accountCode': account_code,
            'bankCode': bank_code,
            'counterpartyBankBic': nominal_bik,
            'counterpartyAccountNumber': nominal_account,
            'counterpartyName': nominal_name,
            'paymentAmount': f'{int(amount)}.00',
            'paymentDate': datetime.utcnow().strftime('%Y-%m-%d'),
            'paymentPurpose': (purpose or 'Пополнение номинального счёта компании')[:210],
        }
        inn = current_app.config.get('CONSOLE_NOMINAL_INN') or ''
        if inn:
            payload['counterpartyINN'] = inn

        data = TochkaService._post('payment/v1.0/for-sign', payload)
        return {
            'created': True,
            'request_id': data.get('requestId'),
            'redirect_url': data.get('redirectURL') or data.get('redirectUrl'),
        }
