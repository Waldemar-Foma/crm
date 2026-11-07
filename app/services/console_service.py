"""
ConsoleService — интеграция с Консоль.Про (сервис «Консоль.Самозанятые»).

Цепочка: задание → акт → оплата.

Ключевые правила площадки (август 2026):
  - Исполнителя назначить напрямую нельзя; передаём contractor_ids как «приоритет».
  - После публикации цену можно только повысить, количество — в обе стороны (>=1).
  - Задание создаётся в будущем, для удалённой работы ≤ 30 дней.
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
            try:
                client.update_duty_quantity(duty_id, quantity=count)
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

            # Успех: находим задачу по act_id
            task = ConsoleWeeklyTask.query.filter(
                ConsoleWeeklyTask.additional_task_id.like(f'%act_{act_id}%')
            ).first()
            if task:
                task.status = ConsoleTaskStatus.PAID.value
                Lesson.query.filter(
                    Lesson.weekly_task_id == task.id
                ).update(
                    {Lesson.payout_status: PayoutStatus.PAID.value},
                    synchronize_session=False,
                )

            # Сохраняем чек НПД в комментарий задачи (не миграции)
            receipt = act.get('receipt')
            if task and receipt:
                task.additional_task_id = f'{task.additional_task_id}|receipt:{receipt}'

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

    @staticmethod
    def withdraw_tutor_funds(tutor_id: int, amount: int = None) -> dict:
        """Отключено: выплаты идут через Консоль.Про после подписания акта."""
        raise NotImplementedError(
            'Выплаты осуществляются автоматически через Консоль.Про '
            'на привязанную карту/СБП самозанятого после подписания акта. '
            'Ручной вывод отключён.'
        )