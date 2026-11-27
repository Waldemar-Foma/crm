"""
ConsoleService — интеграция с Консоль.Про (сервис «Консоль.Самозанятые»).

Цепочка: задание → акт → оплата.

Ключевые правила площадки (август 2026):
  - Исполнителя назначить напрямую нельзя; в задании он только приоритетный.
  - Объём услуги передаётся в часах проведённых занятий.
  - Период задания — даты этих занятий. PAID без статуса paid в Консоли не ставится.
  - Приёмка результата — только при подписанном с двух сторон договоре
    и заполненном фактическом количестве по всем услугам.
  - Договоры через API не подписываются — только в кабинете компании.
  - Webhook приходит только по событиям заданий; подписание и оплату актов
    CRM опрашивает сама (GET /v2/acts?updated_at_from=...).

Маппинг на существующие модели (без миграций):
  - ConsoleWeeklyTask.reserve_task_id   ← реальный task_id из Консоли
  - ConsoleWeeklyTask.additional_task_id ← "duty_<duty_id>:act_<act_id>" (после finalize)
  - ConsoleWeeklyTask.batch_id           ← id ConsolePayoutBatch
  - ConsolePayoutBatch.console_batch_id  ← id реестра/пачки актов (мы используем batch.id)
  - User.phone                           ← ключ поиска contractor_id

Состояние (курсор опроса актов, кэш contractor_id) — в SystemSettings.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import date, datetime, timedelta
from typing import Optional

from app import db
from app.models.console_payout import ConsoleWeeklyTask, ConsolePayoutBatch
from app.models.lesson import Lesson
from app.models.settings import SystemSettings
from app.models.tutor_wallet import TutorWallet
from app.models.user import User
from app.models.enums import (
    ConsoleTaskStatus,
    ConsoleBatchStatus,
    LessonOutcome,
    PayoutStatus,
    Role,
)
from app.services.audit_service import AuditService
from app.services.console_api_client import ConsoleApiClient, ConsoleApiError
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)

# Ключи в SystemSettings
SETTINGS_LAST_ACTS_POLL = 'console_last_acts_poll_ts'
SETTINGS_CONTRACTOR_CACHE = 'console_contractor_cache'
SETTINGS_CONTRACTOR_CACHE_TTL = 24 * 3600  # сутки


class ConsoleService:

    # ============================================================
    # ХЕЛПЕРЫ: состояние и кэш
    # ============================================================

    @staticmethod
    def _get_last_acts_poll_ts() -> int:
        raw = SystemSettings.get(SETTINGS_LAST_ACTS_POLL, '0')
        try:
            return int(raw)
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _set_last_acts_poll_ts(ts: int) -> None:
        SystemSettings.set(SETTINGS_LAST_ACTS_POLL, str(int(ts)))

    @staticmethod
    def _load_contractor_cache() -> dict:
        raw = SystemSettings.get(SETTINGS_CONTRACTOR_CACHE, '{}')
        try:
            return json.loads(raw or '{}')
        except (TypeError, ValueError):
            return {}

    @staticmethod
    def _save_contractor_cache(cache: dict) -> None:
        SystemSettings.set(SETTINGS_CONTRACTOR_CACHE, json.dumps(cache, ensure_ascii=False))

    @staticmethod
    def _normalize_phone(phone: str) -> str:
        """Приводит телефон к виду 79001234567."""
        if not phone:
            return ''
        digits = ''.join(c for c in str(phone) if c.isdigit())
        if len(digits) == 11 and digits[0] == '8':
            digits = '7' + digits[1:]
        return digits

    @staticmethod
    def _get_contractor_id(client: ConsoleApiClient, tutor: User) -> Optional[str]:
        """
        Возвращает contractor_id по телефону репетитора.
        Кэш в SystemSettings (TTL — сутки).
        """
        phone = ConsoleService._normalize_phone(tutor.phone)
        if not phone:
            logger.warning('Tutor #%s: не указан телефон — не могу найти contractor', tutor.id)
            return None

        cache = ConsoleService._load_contractor_cache()
        now = int(datetime.utcnow().timestamp())

        entry = cache.get(phone)
        if entry and now - int(entry.get('ts', 0)) < SETTINGS_CONTRACTOR_CACHE_TTL:
            return entry.get('contractor_id')

        try:
            contractor = client.get_contractor_by_phone(phone)
        except ConsoleApiError as e:
            logger.error('Tutor #%s: ошибка поиска contractor: %s', tutor.id, e)
            return None

        if not contractor:
            logger.warning('Tutor #%s: contractor по телефону %s не найден', tutor.id, phone)
            return None

        moi_status = contractor.get('moi_nalog_status')
        if moi_status != 'ok':
            logger.warning(
                'Tutor #%s: статус «Мой налог» = %s (не ok). Задание не создаём.',
                tutor.id, moi_status,
            )
            return None

        contractor_id = str(contractor.get('id') or contractor.get('contractor_id') or '')
        if not contractor_id:
            logger.warning('Tutor #%s: в ответе contractor нет id', tutor.id)
            return None

        cache[phone] = {'contractor_id': contractor_id, 'ts': now}
        ConsoleService._save_contractor_cache(cache)
        return contractor_id

    # ============================================================
    # 1. Создание заданий на будущую неделю
    # ============================================================

    @staticmethod
    def create_period_tasks(target_week_start: Optional[date] = None) -> list:
        """
        Создаёт задания в Консоли на неделю, начинающуюся с target_week_start
        (по умолчанию — следующий понедельник).

        Возвращает список созданных ConsoleWeeklyTask.
        """
        client = ConsoleApiClient()

        if target_week_start is None:
            today = date.today()
            # следующий понедельник (строго в будущем)
            days_ahead = (7 - today.weekday()) or 7
            target_week_start = today + timedelta(days=days_ahead)

        week_start = target_week_start
        week_end = week_start + timedelta(days=6)

        if week_start <= date.today():
            raise ValueError('Начало задания должно быть в будущем')
        if (week_end - week_start).days > 30:
            raise ValueError('Длительность задания не может превышать 30 дней')

        active_tutors = User.query.filter_by(
            role=Role.TUTOR.value,
            is_active=True,
        ).all()

        created: list[ConsoleWeeklyTask] = []

        for tutor in active_tutors:
            existing = ConsoleWeeklyTask.query.filter_by(
                tutor_id=tutor.id,
                week_start=week_start,
            ).first()
            if existing:
                continue

            contractor_id = ConsoleService._get_contractor_id(client, tutor)
            if not contractor_id:
                continue

            # Ориентировочная сумма: цена/час × примерное число часов в неделю.
            # Цена берётся из RateService (снимок), но в момент создания задания
            # нам нужен «потолок». Берём базовую ставку репетитора.
            base_rate = int(tutor.hourly_rate or 0)
            if base_rate <= 0:
                logger.warning(
                    'Tutor #%s: не задана hourly_rate — пропускаем создание задания',
                    tutor.id,
                )
                continue

            title = f'Услуга по проведению индивидуальных онлайн-занятий ({tutor.full_name})'
            estimated_hours = 20  # среднее число часов в неделю — для ориентировочной суммы
            estimated_amount = base_rate * estimated_hours

            try:
                resp = client.create_task(
                    contractor_id=contractor_id,
                    title=title,
                    since_date=week_start.isoformat(),
                    upto_date=week_end.isoformat(),
                    price=base_rate,
                    estimated_amount=estimated_amount,
                    unit='час',
                    remote_work=True,
                )
            except ConsoleApiError as e:
                logger.error('Tutor #%s: create_task ошибка: %s', tutor.id, e)
                NotificationService.send(
                    user_id=tutor.id,
                    title='Не удалось создать задание в Консоли',
                    message=f'Репетитор: {tutor.full_name}\nОшибка: {e}',
                    type='danger',
                    is_sticky=True,
                )
                continue

            task_id = str(resp.get('id') or resp.get('task_id') or '')
            if not task_id:
                logger.error('Tutor #%s: create_task вернул без id: %s', tutor.id, resp)
                continue

            # Публикация
            try:
                client.submit_task(task_id)
            except ConsoleApiError as e:
                logger.error('Tutor #%s: submit_task(%s) ошибка: %s', tutor.id, task_id, e)

            task = ConsoleWeeklyTask(
                tutor_id=tutor.id,
                week_start=week_start,
                week_end=week_end,
                status=ConsoleTaskStatus.RESERVED.value,
                reserve_task_id=task_id,
            )
            db.session.add(task)
            created.append(task)

        db.session.commit()
        logger.info('create_period_tasks: создано %d заданий на неделю %s', len(created), week_start)
        return created

    # ============================================================
    # 2. Проверка назначений и договоров (cron: каждые 30 мин)
    # ============================================================

    @staticmethod
    def check_task_assignments_and_contracts() -> dict:
        """
        Обходит RESERVED задачи и проверяет:
          - назначен ли ожидаемый contractor (иначе — алерт директору);
          - статус договора (waiting_for_company → напоминание директору,
            signed → CONFIRMED).
        """
        client = ConsoleApiClient()
        director = User.query.filter_by(role=Role.DIRECTOR.value, is_active=True).first()

        tasks = ConsoleWeeklyTask.query.filter_by(
            status=ConsoleTaskStatus.RESERVED.value,
        ).all()

        confirmed = 0
        alerts = 0

        for task in tasks:
            if not task.reserve_task_id:
                continue
            try:
                details = client.get_task_details(task.reserve_task_id)
            except ConsoleApiError as e:
                logger.error('get_task_details(%s): %s', task.reserve_task_id, e)
                continue

            # --- проверка contractor ---
            expected_tutor = User.query.get(task.tutor_id)
            expected_contractor = ConsoleService._get_contractor_id(client, expected_tutor) \
                if expected_tutor else None

            responses = details.get('responses') or []
            accepted = next(
                (r for r in responses if r.get('status') in ('accepted', 'preaccepted')),
                None,
            )
            if accepted:
                actual_contractor = str(
                    accepted.get('contractor_id')
                    or (accepted.get('contractor') or {}).get('id')
                    or ''
                )
                if expected_contractor and actual_contractor and \
                        actual_contractor != expected_contractor:
                    if director:
                        NotificationService.send(
                            user_id=director.id,
                            title='⚠️ Консоль назначила другого исполнителя',
                            message=(
                                f'Задание #{task.id} (tutor #{task.tutor_id}, '
                                f'{expected_tutor.full_name if expected_tutor else "?"}). '
                                f'Ожидали contractor {expected_contractor}, назначен '
                                f'{actual_contractor}. Можно отозвать не позднее чем за час до начала.'
                            ),
                            type='danger',
                            is_sticky=True,
                        )
                    alerts += 1

            # --- проверка договора ---
            contract_status = details.get('contract_signing_status')
            if contract_status == 'waiting_for_company':
                if director:
                    NotificationService.send(
                        user_id=director.id,
                        title='Требуется подписать договор в Консоли',
                        message=(
                            f'Задание #{task.id}, репетитор: '
                            f'{expected_tutor.full_name if expected_tutor else "—"}. '
                            f'Подпишите договор в веб-кабинете Консоли.'
                        ),
                        type='warning',
                        is_sticky=True,
                    )
                continue

            if contract_status == 'signed':
                task.status = ConsoleTaskStatus.CONFIRMED.value
                confirmed += 1

        db.session.commit()
        return {'checked': len(tasks), 'confirmed': confirmed, 'alerts': alerts}

    # ============================================================
    # 3. Сведение факта уроков и создание акта
    # ============================================================

    @staticmethod
    def reconcile_and_build_batch(target_week_start: Optional[date] = None) -> Optional[ConsolePayoutBatch]:
        """
        По наступлении конца недели:
          - 0 уроков → reject_task (CANCELLED);
          - иначе: update_duty_quantity → accept_task → finalize_task;
          - создаёт ConsolePayoutBatch(DRAFT).
        """
        client = ConsoleApiClient()

        if target_week_start is None:
            today = date.today()
            # конец текущей недели (сегодня — воскресенье)
            target_week_start = today - timedelta(days=today.weekday())

        week_start = target_week_start
        week_end = week_start + timedelta(days=6)

        tasks = ConsoleWeeklyTask.query.filter_by(week_start=week_start).all()
        if not tasks:
            return None

        batch = ConsolePayoutBatch.query.filter_by(week_start=week_start).first()
        if not batch:
            director = User.query.filter_by(role=Role.DIRECTOR.value).first()
            if not director:
                raise ValueError('Директор не найден')
            batch = ConsolePayoutBatch(
                director_id=director.id,
                week_start=week_start,
                week_end=week_end,
                status=ConsoleBatchStatus.DRAFT.value,
            )
            db.session.add(batch)
            db.session.flush()

        total_amount = 0
        tutors_count = 0

        for task in tasks:
            if not task.reserve_task_id:
                continue

            lessons = Lesson.query.filter(
                Lesson.tutor_id == task.tutor_id,
                Lesson.scheduled_at >= datetime.combine(week_start, datetime.min.time()),
                Lesson.scheduled_at <= datetime.combine(week_end, datetime.max.time()),
                Lesson.outcome.in_([LessonOutcome.CONDUCTED.value, LessonOutcome.CHARGED.value]),
                Lesson.is_paid == True,
                Lesson.is_rolled_back == False,
            ).all()
            count = len(lessons)
            earned = sum(l.tutor_earned_rub or 0 for l in lessons)

            # 0 уроков → reject
            if count == 0:
                try:
                    client.reject_task(task.reserve_task_id)
                except ConsoleApiError as e:
                    logger.error('reject_task(%s): %s', task.reserve_task_id, e)
                task.status = ConsoleTaskStatus.CANCELLED.value
                continue

            # Получаем детали (нужен duty_id)
            try:
                details = client.get_task_details(task.reserve_task_id)
            except ConsoleApiError as e:
                logger.error('get_task_details(%s): %s', task.reserve_task_id, e)
                continue

            if details.get('contract_signing_status') != 'signed':
                logger.warning(
                    'Task %s: договор не подписан (status=%s) — пропускаем приёмку',
                    task.id, details.get('contract_signing_status'),
                )
                continue

            duties = details.get('duties') or []
            if not duties:
                logger.warning('Task %s: нет duties — пропускаем', task.id)
                continue
            duty_id = str(duties[0].get('id') or '')
            if not duty_id:
                logger.warning('Task %s: duty без id — пропускаем', task.id)
                continue

            # Внести фактическое количество (цена не меняется — правило площадки)
            hours = round(sum(float(lesson.duration_hours or 0) for lesson in lessons), 2)
            try:
                client.update_duty_quantity(
                    duty_id,
                    quantity=max(hours, 1),
                    duty=duties[0],
                )
            except ConsoleApiError as e:
                logger.error('update_duty_quantity(%s, %d): %s', duty_id, count, e)
                continue

            # Приёмка
            try:
                client.accept_task(task.reserve_task_id)
            except ConsoleApiError as e:
                logger.error('accept_task(%s): %s', task.reserve_task_id, e)
                continue

            # Создание акта
            try:
                act_resp = client.finalize_task(
                    task.reserve_task_id,
                    act_date=week_end.isoformat(),
                )
            except ConsoleApiError as e:
                logger.error('finalize_task(%s): %s', task.reserve_task_id, e)
                continue

            act_id = ''
            items = act_resp.get('items') or act_resp.get('acts') or []
            if items:
                act_id = str(items[0].get('id') or '')
            if not act_id:
                act_id = str(act_resp.get('id') or act_resp.get('act_id') or '')

            task.additional_task_id = f'duty_{duty_id}:act_{act_id}'
            task.conducted_lessons_count = count
            task.total_payout_amount = earned
            task.status = ConsoleTaskStatus.EXPANDED.value  # работа завершена, ждём акт
            task.batch_id = batch.id

            for lesson in lessons:
                lesson.weekly_task_id = task.id
                lesson.payout_status = PayoutStatus.FROZEN.value

            total_amount += earned
            tutors_count += 1

        batch.total_amount = total_amount
        batch.tutors_count = tutors_count
        db.session.commit()

        logger.info('reconcile_and_build_batch: batch #%s, tutors=%d, amount=%d',
                    batch.id, tutors_count, total_amount)
        return batch

    # ============================================================
    # 4. Подписание актов (директор)
    # ============================================================

    @staticmethod
    def approve_batch(batch_id: int, director_id: int, reason: str = None) -> ConsolePayoutBatch:
        """
        Директор подтверждает пачку:
          - проверяет баланс номинального счёта (баланс >= сумма + buffer);
          - подписывает акты (sign_act);
          - отправляет sign_url репетитору (уведомление);
          - статус APPROVED.
        """
        client = ConsoleApiClient()

        batch = ConsolePayoutBatch.query.get(batch_id)
        if not batch:
            raise ValueError('Пачка не найдена')
        if batch.status != ConsoleBatchStatus.DRAFT.value:
            raise ValueError(f'Пачка в статусе {batch.status}, нельзя подтвердить')
        if not reason or len(reason.strip()) < 30:
            raise ValueError('Причина должна быть не менее 30 символов')

        # Проверка баланса номинального счёта
        try:
            nom = client.get_nominal_balance()
        except ConsoleApiError as e:
            raise ValueError(f'Не удалось проверить баланс номинального счёта: {e}')

        balance = int(nom.get('balance') or nom.get('amount') or 0)
        commission = int(nom.get('commission') or 0)
        from flask import current_app
        buffer = current_app.config.get('CONSOLE_NOMINAL_ACCOUNT_MIN_BUFFER', 0)
        required = int(batch.total_amount or 0) + commission + buffer
        if balance < required:
            raise ValueError(
                f'Недостаточно средств на номинальном счёте: '
                f'{balance} ₽ < требуется {required} ₽ (с комиссией и буфером). '
                f'Пополните номинальный счёт в кабинете Консоли.'
            )

        tasks = ConsoleWeeklyTask.query.filter_by(batch_id=batch.id).all()
        signed = 0

        for task in tasks:
            if not task.additional_task_id:
                continue
            try:
                duty_part, act_part = task.additional_task_id.split(':')
                act_id = act_part.replace('act_', '')
            except ValueError:
                logger.warning('Task %s: не разобрать additional_task_id=%s',
                               task.id, task.additional_task_id)
                continue

            try:
                client.sign_act(act_id)
            except ConsoleApiError as e:
                logger.error('sign_act(%s): %s', act_id, e)
                continue

            # Получаем ссылку для подписи исполнителем
            try:
                act_details = client.get_act_details(act_id)
            except ConsoleApiError as e:
                logger.error('get_act_details(%s): %s', act_id, e)
                act_details = {}

            sign_url = act_details.get('sign_url')
            tutor = User.query.get(task.tutor_id)
            if tutor and sign_url:
                NotificationService.send(
                    user_id=tutor.id,
                    title='Подпишите акт в Консоли',
                    message=(
                        f'Акт по заданию #{task.id} готов к подписи.\n'
                        f'Сумма: {task.total_payout_amount} ₽.\n'
                        f'Перейдите по ссылке: {sign_url}'
                    ),
                    type='warning',
                    is_sticky=True,
                    link=sign_url,
                )
            signed += 1

        batch.status = ConsoleBatchStatus.APPROVED.value
        batch.approved_at = datetime.utcnow()
        batch.console_batch_id = f'batch_{batch.id}'

        # Аудит
        AuditService.log_payout_batch_start(
            user_id=director_id,
            batch_id=batch.id,
            reason=reason,
            total_amount=batch.total_amount,
            tutors_count=batch.tutors_count,
        )

        db.session.commit()
        logger.info('approve_batch: batch #%s APPROVED, подписано %d актов', batch.id, signed)
        return batch

    # ============================================================
    # 5. Синхронизация оплаты актов (cron: каждый час)
    # ============================================================

    @staticmethod
    def sync_payout_execution() -> dict:
        """
        Опрашивает акты:
          - при status == 'accepted' → pay_act;
          - после оплаты проверяет payment.error_details;
          - успех → PayoutStatus.PAID + сохранить чек НПД;
          - ошибка → уведомление директору.
        """
        client = ConsoleApiClient()
        last_ts = ConsoleService._get_last_acts_poll_ts()
        now_ts = int(datetime.utcnow().timestamp())

        try:
            data = client.list_acts(updated_at_from=last_ts)
        except ConsoleApiError as e:
            logger.error('list_acts(updated_at_from=%s): %s', last_ts, e)
            return {'error': str(e)}

        acts = data.get('items') or data.get('acts') or data.get('data') or []
        paid = 0
        errors = 0

        for act in acts:
            act_id = str(act.get('id') or '')
            status = act.get('status')
            if not act_id:
                continue

            # Оплачиваем только accepted
            if status == 'accepted':
                try:
                    client.pay_act(act_id)
                except ConsoleApiError as e:
                    logger.error('pay_act(%s): %s', act_id, e)
                    errors += 1
                    continue
                # перечитываем после оплаты
                try:
                    act = client.get_act_details(act_id)
                except ConsoleApiError as e:
                    logger.error('get_act_details(%s) после pay_act: %s', act_id, e)
                    continue
                status = act.get('status')

            if status != 'paid':
                continue

            payment = act.get('payment') or {}
            error_details = payment.get('error_details')
            if error_details:
                errors += 1
                director = User.query.filter_by(role=Role.DIRECTOR.value).first()
                if director:
                    NotificationService.send(
                        user_id=director.id,
                        title=f'⚠️ Ошибка оплаты акта {act_id}',
                        message=f'payment.error_details: {error_details}',
                        type='danger',
                        is_sticky=True,
                    )
                continue

            task = ConsoleWeeklyTask.query.filter(
                ConsoleWeeklyTask.additional_task_id.like(f'%act_{act_id}%')
            ).first()
            if not task:
                logger.warning('sync_payout_execution: акт %s без локального задания', act_id)
                continue
            receipt = act.get('receipt')
            if receipt and task.additional_task_id and 'receipt:' not in task.additional_task_id:
                task.additional_task_id = f'{task.additional_task_id}|receipt:{receipt}'
            if task.status != ConsoleTaskStatus.PAID.value:
                ConsoleService._mark_task_paid(task)
            paid += 1

        ConsoleService._set_last_acts_poll_ts(now_ts)
        db.session.commit()

        logger.info('sync_payout_execution: paid=%d, errors=%d', paid, errors)
        return {'acts_seen': len(acts), 'paid': paid, 'errors': errors}

    # ============================================================
    # 6. Разморозка (оставлено как было)
    # ============================================================

    @staticmethod
    def unfreeze_tutor_balances() -> dict:
        """Переводит frozen_balance → available_balance у всех репетиторов."""
        wallets = TutorWallet.query.all()
        total_unfrozen = 0
        tutors_count = 0
        for wallet in wallets:
            if wallet.frozen_balance and wallet.frozen_balance > 0:
                wallet.available_balance = (wallet.available_balance or 0) + wallet.frozen_balance
                total_unfrozen += wallet.frozen_balance
                wallet.frozen_balance = 0
                tutors_count += 1

        Lesson.query.filter(
            Lesson.payout_status == PayoutStatus.FROZEN.value
        ).update(
            {Lesson.payout_status: PayoutStatus.AVAILABLE.value},
            synchronize_session=False,
        )

        db.session.commit()
        logger.info('unfreeze_tutor_balances: %d ₽, %d репетиторов', total_unfrozen, tutors_count)
        return {'total_unfrozen': total_unfrozen, 'tutors_count': tutors_count}

    # ============================================================
    # 7. Ручной вывод — отключён
    # ============================================================

    # ============================================================
    # 8. Выдача заданий только на оплаченные часы (кнопка руководителя)
    # ============================================================

    @staticmethod
    def _client_or_mock():
        """Без токена работаем локально: Консоль в этом контуре недоступна."""
        from flask import current_app
        token = current_app.config.get('CONSOLE_API_TOKEN') or ''
        if not token:
            return None
        return ConsoleApiClient()

    @staticmethod
    def payout_readiness() -> dict:
        """Сводка окна «Выплаты»: проведено, оплачено клиентом, сумма, статус задания."""
        from collections import defaultdict
        from app.services.balance_service import BalanceService

        lessons = Lesson.query.filter(
            Lesson.is_trial == False,
            Lesson.is_rolled_back == False,
            Lesson.outcome.in_(BalanceService.PAID_OUTCOMES),
        ).all()

        grouped = defaultdict(lambda: {
            'conducted': 0.0,
            'paid': 0.0,
            'amount': 0,
            'ready': 0,
            'issued': 0,
            'done': 0,
        })
        for lesson in lessons:
            bucket = grouped[lesson.tutor_id]
            hours = float(lesson.duration_hours or 0)
            bucket['conducted'] += hours
            if not lesson.is_paid:
                continue
            bucket['paid'] += hours
            earned = int(lesson.tutor_earned_rub or 0)
            if lesson.payout_status == PayoutStatus.PAID.value:
                bucket['done'] += 1
            elif lesson.weekly_task_id:
                bucket['issued'] += 1
                bucket['amount'] += earned
            elif lesson.payout_status == PayoutStatus.FROZEN.value:
                bucket['ready'] += 1
                bucket['amount'] += earned

        rows = []
        for tutor_id, bucket in grouped.items():
            tutor = User.query.get(tutor_id)
            if bucket['ready']:
                state = 'Ожидает задания'
            elif bucket['issued']:
                state = 'Задание выдано'
            elif bucket['done']:
                state = 'Выплачено'
            else:
                state = 'Ждёт оплаты клиента'
            rows.append({
                'tutor_id': tutor_id,
                'tutor_name': tutor.full_name if tutor else f'#{tutor_id}',
                'conducted_hours': round(bucket['conducted'], 2),
                'paid_hours': round(bucket['paid'], 2),
                'hours': round(bucket['paid'] if bucket['ready'] or bucket['issued'] else 0, 2),
                'amount': bucket['amount'],
                'state': state,
                'subjects': '',
                'lessons': bucket['ready'],
            })
        rows.sort(key=lambda row: row['tutor_name'])

        ready_rows = [row for row in rows if row['state'] == 'Ожидает задания']
        open_tasks = ConsoleWeeklyTask.query.filter(
            ConsoleWeeklyTask.status.notin_([
                ConsoleTaskStatus.PAID.value,
                ConsoleTaskStatus.CANCELLED.value,
            ])
        ).all()
        waiting = []
        for task in open_tasks:
            tutor = User.query.get(task.tutor_id)
            waiting.append({
                'task_id': task.id,
                'tutor_name': tutor.full_name if tutor else f'#{task.tutor_id}',
                'hours': task.conducted_lessons_count,
                'amount': task.total_payout_amount,
                'status': task.status,
                'console_task_id': task.reserve_task_id,
            })

        return {
            'rows': rows,
            'to_issue': ready_rows,
            'to_issue_amount': sum(r['amount'] for r in ready_rows),
            'to_issue_hours': round(sum(r['hours'] for r in ready_rows), 2),
            'waiting_payment': waiting,
            'waiting_amount': sum(w['amount'] for w in waiting),
        }

    @staticmethod
    def issue_tasks_for_paid_hours(director_id: int) -> dict:
        """
        Задания только по часам «проведён и оплачен клиентом».

        Консоль не принимает задание задним числом: период задания — со следующего
        дня. В комментарии и в CRM-неделе зафиксированы уже проведённые занятия.
        """
        from collections import defaultdict
        from app.services.balance_service import BalanceService

        client = ConsoleService._client_or_mock()
        if client is None:
            return {
                'created': [],
                'skipped': [{'reason': 'API Консоль.Про не настроен, задание не создано'}],
                'mock': False,
            }
        lessons = Lesson.query.filter(
            Lesson.is_paid == True,
            Lesson.is_trial == False,
            Lesson.is_rolled_back == False,
            Lesson.weekly_task_id.is_(None),
            Lesson.payout_status == PayoutStatus.FROZEN.value,
            Lesson.outcome.in_(BalanceService.PAID_OUTCOMES),
        ).order_by(Lesson.scheduled_at.asc()).all()

        by_tutor = defaultdict(list)
        for lesson in lessons:
            by_tutor[lesson.tutor_id].append(lesson)

        created = []
        skipped = []

        for tutor_id, tutor_lessons in by_tutor.items():
            tutor = User.query.get(tutor_id)
            amount = sum(int(l.tutor_earned_rub or 0) for l in tutor_lessons)
            hours = round(sum(float(l.duration_hours or 0) for l in tutor_lessons), 2)
            conducted_dates = [l.scheduled_at.date() for l in tutor_lessons if l.scheduled_at]
            if not conducted_dates:
                skipped.append({'tutor_id': tutor_id, 'reason': 'Нет даты проведённого занятия'})
                continue
            since = min(conducted_dates)
            upto = max(conducted_dates)
            week_start = since - timedelta(days=since.weekday())
            week_end = week_start + timedelta(days=6)
            if amount < 100:
                skipped.append({
                    'tutor_id': tutor_id,
                    'reason': f'Сумма {amount} ₽ меньше минимума Консоли 100 ₽',
                })
                continue

            duties_map = defaultdict(lambda: {'hours': 0.0, 'names': set()})
            for lesson in tutor_lessons:
                ss = lesson.student_subject
                rate = int(lesson.rate_per_hour or 0)
                if not rate and ss:
                    rate = int(ss.tutor_rate_snapshot or 0)
                name = ss.subject.full_name if ss and ss.subject else 'занятие'
                duties_map[rate]['hours'] += float(lesson.duration_hours or 0)
                duties_map[rate]['names'].add(name)

            duties = []
            for rate, info in list(duties_map.items())[:4]:
                qty = ConsoleService.hours_quantity(info['hours'])
                if qty <= 0 or rate <= 0:
                    continue
                subjects = ', '.join(sorted(info['names']))
                duties.append({
                    'title': f'Услуга по проведению индивидуальных онлайн-занятий ({subjects})',
                    'unit': 'час',
                    'price': int(rate),
                    'quantity': qty,
                })
            if not duties:
                skipped.append({'tutor_id': tutor_id, 'reason': 'Не удалось собрать объём услуг в часах'})
                continue

            existing = ConsoleWeeklyTask.query.filter(
                ConsoleWeeklyTask.tutor_id == tutor_id,
                ConsoleWeeklyTask.week_start == week_start,
                ConsoleWeeklyTask.status.notin_([
                    ConsoleTaskStatus.PAID.value,
                    ConsoleTaskStatus.CANCELLED.value,
                ]),
            ).first()
            if existing:
                for lesson in tutor_lessons:
                    lesson.weekly_task_id = existing.id
                existing.conducted_lessons_count = int(existing.conducted_lessons_count or 0) + len(tutor_lessons)
                existing.conducted_hours = round(float(existing.conducted_hours or 0) + hours, 2)
                existing.total_payout_amount = int(existing.total_payout_amount or 0) + amount
                skipped.append({
                    'tutor_id': tutor_id,
                    'task_id': existing.id,
                    'reason': 'Занятие добавлено в уже созданное задание, повторно не публикуется',
                })
                continue

            comment = (
                f'Оплата уже проведённых и оплаченных клиентом занятий '
                f'за неделю {week_start.isoformat()} — {week_end.isoformat()}. '
                f'Часов: {hours:g}. Сумма исполнителю: {amount} ₽.'
            )

            contractor_id = ConsoleService._get_contractor_id(client, tutor)
            if not contractor_id:
                skipped.append({
                    'tutor_id': tutor_id,
                    'reason': 'Исполнитель не найден в Консоли или статус «Мой налог» не ok',
                })
                continue
            try:
                resp = client.create_task(
                    contractor_id=contractor_id,
                    title='Услуга по проведению индивидуальных онлайн-занятий',
                    since_date=since.isoformat(),
                    upto_date=upto.isoformat(),
                    estimated_amount=amount,
                    duties=duties,
                    company_comment=comment,
                )
                task_id = str(resp.get('id') or resp.get('task_id') or '')
                if not task_id:
                    raise ConsoleApiError('Консоль не вернула id задания')
                client.submit_task(task_id)
            except ConsoleApiError as e:
                skipped.append({'tutor_id': tutor_id, 'reason': str(e)})
                continue

            task = ConsoleWeeklyTask(
                tutor_id=tutor_id,
                week_start=week_start,
                week_end=week_end,
                status=ConsoleTaskStatus.RESERVED.value,
                reserve_task_id=task_id,
                conducted_lessons_count=len(tutor_lessons),
                conducted_hours=hours,
                total_payout_amount=amount,
            )
            db.session.add(task)
            db.session.flush()
            for lesson in tutor_lessons:
                lesson.weekly_task_id = task.id
            created.append({
                'tutor_id': tutor_id,
                'tutor_name': tutor.full_name if tutor else '',
                'task_id': task.id,
                'console_task_id': task_id,
                'hours': round(hours, 2),
                'amount': amount,
                'mock': False,
            })

        db.session.commit()
        return {'created': created, 'skipped': skipped, 'mock': False}

    @staticmethod
    def pay_issued_tasks(director_id: int, reason: str) -> dict:
        """
        Кнопка «Выплатить репетиторам».
        Сначала черновик перевода с расчётного счёта ИП на номинальный счёт,
        затем оплата актов. PAID ставится только после статуса paid в Консоли.
        """
        from app.services.tochka_service import TochkaService

        if not reason or len(reason.strip()) < 30:
            raise ValueError('Причина выплаты должна быть не менее 30 символов')

        tasks = ConsoleWeeklyTask.query.filter(
            ConsoleWeeklyTask.status.notin_([
                ConsoleTaskStatus.PAID.value,
                ConsoleTaskStatus.CANCELLED.value,
            ])
        ).all()
        if not tasks:
            raise ValueError('Нет заданий, готовых к выплате. Сначала выдайте задания.')

        total = sum(int(t.total_payout_amount or 0) for t in tasks)
        topup = {}
        try:
            topup = TochkaService.create_nominal_topup(
                total,
                purpose='Пополнение номинального счёта компании',
            )
        except ValueError as e:
            topup = {'created': False, 'reason': str(e)}

        client = ConsoleService._client_or_mock()
        paid = []
        errors = []

        director = User.query.get(director_id)
        batch = ConsolePayoutBatch(
            director_id=director_id,
            week_start=min(t.week_start for t in tasks),
            week_end=max(t.week_end for t in tasks),
            total_amount=total,
            tutors_count=len({t.tutor_id for t in tasks}),
            status=ConsoleBatchStatus.APPROVED.value,
            approved_at=datetime.utcnow(),
        )
        db.session.add(batch)
        db.session.flush()

        for task in tasks:
            task.batch_id = batch.id
            if client is None or not task.reserve_task_id or str(task.reserve_task_id).startswith('mock-'):
                errors.append({
                    'task_id': task.id,
                    'error': 'Оплата не подтверждена: нет проверенного задания в Консоль.Про',
                })
                continue
            try:
                ConsoleService._finalize_and_pay_remote(client, task)
            except (ConsoleApiError, ValueError) as e:
                errors.append({'task_id': task.id, 'error': str(e)})
                db.session.commit()
                continue

            ConsoleService._mark_task_paid(task)
            paid.append({
                'task_id': task.id,
                'tutor_id': task.tutor_id,
                'amount': task.total_payout_amount,
            })
            db.session.commit()

        if paid and not errors:
            batch.status = ConsoleBatchStatus.PAID.value
        batch.console_batch_id = f'batch_{batch.id}'

        AuditService.log_payout_batch_start(
            user_id=director_id,
            batch_id=batch.id,
            reason=reason.strip(),
            total_amount=sum(p['amount'] for p in paid),
            tutors_count=len(paid),
        )
        db.session.commit()
        return {
            'batch_id': batch.id,
            'paid': paid,
            'errors': errors,
            'total_paid': sum(p['amount'] for p in paid),
            'nominal_topup': topup,
            'mock': client is None,
            'director': director.full_name if director else None,
        }

    @staticmethod
    def _mark_task_paid(task: ConsoleWeeklyTask) -> None:
        task.status = ConsoleTaskStatus.PAID.value
        lessons = Lesson.query.filter_by(weekly_task_id=task.id).all()
        for lesson in lessons:
            if lesson.payout_status == PayoutStatus.PAID.value:
                continue
            earned = int(lesson.tutor_earned_rub or 0)
            wallet = TutorWallet.query.filter_by(tutor_id=lesson.tutor_id).first()
            if wallet and earned:
                wallet.frozen_balance = max(0, int(wallet.frozen_balance or 0) - earned)
                wallet.total_withdrawn = int(wallet.total_withdrawn or 0) + earned
            lesson.payout_status = PayoutStatus.PAID.value

    @staticmethod
    def hours_quantity(hours) -> float:
        """Объём услуги в часах. Ноль и отрицательные значения не подменяются единицей."""
        from decimal import Decimal
        qty = Decimal(str(hours or 0)).quantize(Decimal('0.01'))
        if qty <= 0:
            return 0
        if qty == qty.to_integral_value():
            return int(qty)
        return float(qty)

    @staticmethod
    def _act_id_from_task(task: ConsoleWeeklyTask) -> str:
        raw = task.additional_task_id or ''
        for part in raw.split('|'):
            if part.startswith('act_'):
                return part[4:]
        return ''

    @staticmethod
    def _require_paid_act(client: ConsoleApiClient, act_id: str) -> dict:
        act = client.get_act_details(act_id) or {}
        status = (act.get('status') or '').lower()
        error_details = (act.get('payment') or {}).get('error_details')
        if error_details:
            raise ValueError(f'Оплата не подтверждена: {error_details}')
        if status != 'paid':
            raise ValueError(f'Акт {act_id} не оплачен (статус {status or "неизвестен"})')
        return act

    @staticmethod
    def _finalize_and_pay_remote(client: ConsoleApiClient, task: ConsoleWeeklyTask) -> None:
        act_id = ConsoleService._act_id_from_task(task)
        if act_id:
            act = client.get_act_details(act_id) or {}
            status = (act.get('status') or '').lower()
            error_details = (act.get('payment') or {}).get('error_details')
            if error_details:
                raise ValueError(f'Оплата не подтверждена: {error_details}')
            if status == 'paid':
                return
            if status == 'accepted':
                client.pay_act(act_id)
                ConsoleService._require_paid_act(client, act_id)
                return
            raise ValueError(f'Акт {act_id} нельзя оплатить из статуса {status or "неизвестен"}')

        details = client.get_task_details(task.reserve_task_id)
        if details.get('contract_signing_status') not in (None, 'signed'):
            raise ValueError(
                'Договор ещё не подписан обеими сторонами. '
                'Компания подписывает договор в кабинете Консоли.'
            )
        duties = details.get('duties') or []
        hours = task.conducted_hours
        if hours is None:
            lessons = Lesson.query.filter_by(weekly_task_id=task.id).all()
            hours = round(sum(float(lesson.duration_hours or 0) for lesson in lessons), 2)
        if duties:
            duty_id = str(duties[0].get('id') or '')
            if duty_id:
                client.update_duty_quantity(duty_id, quantity=max(float(hours or 0), 1), duty=duties[0])
        client.accept_task(task.reserve_task_id)
        act_resp = client.finalize_task(task.reserve_task_id, act_date=date.today().isoformat())
        act_id = str(act_resp.get('id') or act_resp.get('act_id') or '')
        items = act_resp.get('items') or act_resp.get('acts') or []
        if items and not act_id:
            act_id = str(items[0].get('id') or '')
        if not act_id:
            raise ValueError('Консоль не вернула id акта')
        task.additional_task_id = f'act_{act_id}'
        db.session.flush()
        client.sign_act(act_id)
        client.pay_act(act_id)
        ConsoleService._require_paid_act(client, act_id)

    @staticmethod
    def offers_for_tutor(user) -> list:
        """Задания Консоли, которые репетитор может принять из своего кабинета."""
        local_rows = ConsoleWeeklyTask.query.filter_by(tutor_id=user.id).order_by(
            ConsoleWeeklyTask.created_at.desc()
        ).limit(20).all()
        try:
            client = ConsoleApiClient()
        except ConsoleApiError:
            client = None
        offers = []
        seen = set()
        for row in local_rows:
            if not row.reserve_task_id:
                continue
            seen.add(str(row.reserve_task_id))
            details = {}
            if client is not None:
                try:
                    details = client.get_task_details(row.reserve_task_id) or {}
                except ConsoleApiError:
                    details = {}
            offers.append(ConsoleService._offer_row(row.reserve_task_id, details))
        if client is not None and user.full_name:
            try:
                remote = client.filter_tasks('submitted') or {}
            except ConsoleApiError:
                remote = {}
            items = remote if isinstance(remote, list) else []
            if isinstance(remote, dict):
                for key in ('items', 'collection', 'tasks', 'data'):
                    if isinstance(remote.get(key), list):
                        items = remote[key]
                        break
            for item in items:
                if not isinstance(item, dict):
                    continue
                task_id = str(item.get('id') or item.get('task_id') or '')
                comment = item.get('company_comment') or ''
                if not task_id or task_id in seen or user.full_name not in comment:
                    continue
                seen.add(task_id)
                offers.append(ConsoleService._offer_row(task_id, item))
        return offers

    @staticmethod
    def _offer_row(task_id: str, details: dict) -> dict:
        state = ConsoleApiClient.task_state(details)
        responses = details.get('responses') or []
        taken = any(
            str(item.get('status') or '') in ('accepted', 'preaccepted')
            for item in responses if isinstance(item, dict)
        ) or state in ('started', 'accepted', 'finalized')
        labels = {
            'created': 'Черновик компании',
            'submitted': 'Можно принять',
            'started': 'Принято, в работе',
            'accepted': 'Компания приняла результат',
            'finalized': 'Акт создан',
            'revoked': 'Отозвано',
            'rejected': 'Не выполнено',
        }
        return {
            'id': task_id,
            'title': details.get('title') or 'Задание Консоли',
            'state': state,
            'state_label': labels.get(state, state or 'Статус уточняется'),
            'can_accept': state == 'submitted' and not taken,
            'taken': taken,
            'task_url': details.get('task_url') or '',
            'period': f"{details.get('since_date') or '—'} — {details.get('upto_date') or '—'}",
            'amount': details.get('estimated_amount'),
        }

    @staticmethod
    def accept_tutor_offer(user, task_id: str) -> dict:
        """Репетитор принимает опубликованное задание, где он приоритетный исполнитель."""
        local = ConsoleWeeklyTask.query.filter_by(
            tutor_id=user.id,
            reserve_task_id=str(task_id),
        ).first()
        client = ConsoleApiClient()
        details = client.get_task_details(task_id) or {}
        comment = details.get('company_comment') or ''
        if local is None and user.full_name and user.full_name not in comment:
            raise ValueError('Это задание вам не выдано')
        if local is None:
            since = details.get('since_date') or date.today().isoformat()
            upto = details.get('upto_date') or since
            local = ConsoleWeeklyTask(
                tutor_id=user.id,
                week_start=date.fromisoformat(str(since)[:10]),
                week_end=date.fromisoformat(str(upto)[:10]),
                reserve_task_id=str(task_id),
                status=ConsoleTaskStatus.RESERVED.value,
            )
            db.session.add(local)
        state = ConsoleApiClient.task_state(details)
        if state in ('started', 'accepted', 'finalized'):
            if local.status == ConsoleTaskStatus.RESERVED.value:
                local.status = ConsoleTaskStatus.CONFIRMED.value
                db.session.commit()
            return {'message': 'Задание уже принято'}
        if state != 'submitted':
            raise ValueError('Принять можно опубликованное задание, которое ещё не в работе')
        contractor = client.get_contractor_by_phone(user.phone or '')
        if not contractor or not contractor.get('id'):
            raise ValueError('В Консоли нет исполнителя с телефоном из вашего профиля')
        try:
            client.respond_to_task(task_id, contractor.get('id'))
        except ConsoleApiError as exc:
            url = details.get('task_url')
            if url and exc.status_code in (403, 404, 405, 422):
                return {
                    'redirect': url,
                    'message': 'Подтвердите принятие на странице задания в Консоли',
                }
            raise
        local.status = ConsoleTaskStatus.CONFIRMED.value
        db.session.commit()
        return {'message': 'Вы приняли задание'}

    @staticmethod
    def withdraw_tutor_funds(tutor_id: int, amount: int = None) -> dict:
        """Отключено: выплаты идут через Консоль.Про после подписания акта."""
        raise NotImplementedError(
            'Выплаты осуществляются автоматически через Консоль.Про '
            'на привязанную карту/СБП самозанятого после подписания акта. '
            'Ручной вывод отключён.'
        )