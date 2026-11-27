from __future__ import annotations

import logging
import time
from typing import Any, Optional

import requests
from flask import current_app


logger = logging.getLogger(__name__)


class ConsoleApiError(Exception):
    """Любая ошибка при вызове API Консоль.Про."""

    def __init__(self, message: str, status_code: int = None, response_text: str = None):
        super().__init__(message)
        self.status_code = status_code
        self.response_text = response_text


def _first_contractor(data):
    """GET /v2/contractors отдаёт список, иногда объект с items/data."""
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        nested = data.get('items') or data.get('data') or data.get('contractors') or []
        items = nested if isinstance(nested, list) else [nested]
    else:
        return None
    for item in items:
        if isinstance(item, dict):
            return item
    return None


class ConsoleApiClient:

    RATE_LIMIT_PER_SEC = 10
    MAX_RETRIES_ON_429 = 3
    DEFAULT_TIMEOUT = 30

    # Минимальный интервал между запросами (1000 / 10 = 100 мс)
    _min_interval_sec = 1.0 / RATE_LIMIT_PER_SEC
    # Время последнего запроса (на процесс — глобально)
    _last_request_ts: float = 0.0

    def __init__(self):
        cfg = current_app.config
        self.token: str = cfg.get('CONSOLE_API_TOKEN', '') or ''
        self.base_tasks: str = (cfg.get('CONSOLE_API_BASE_TASKS') or '').rstrip('/')
        self.base_acts: str = (cfg.get('CONSOLE_API_BASE_ACTS') or '').rstrip('/')

        if not self.token:
            raise ConsoleApiError(
                'CONSOLE_API_TOKEN не задан в конфиге. '
                'Установите переменную окружения CONSOLE_API_TOKEN.'
            )
        if not self.base_tasks or not self.base_acts:
            raise ConsoleApiError(
                'CONSOLE_API_BASE_TASKS / CONSOLE_API_BASE_ACTS не заданы в конфиге.'
            )
    def _throttle(self) -> None:
        """Гарантирует, что между запросами прошло >= _min_interval_sec."""
        now = time.monotonic()
        delta = now - ConsoleApiClient._last_request_ts
        if delta < self._min_interval_sec:
            time.sleep(self._min_interval_sec - delta)

    def _request(
        self,
        method: str,
        url: str,
        *,
        params: Optional[dict] = None,
        json_body: Optional[dict] = None,
    ) -> dict:
        """
        Выполняет HTTP-запрос с rate-limit и повтором при 429.
        Возвращает JSON-ответ (dict). При ошибке — ConsoleApiError.
        """
        headers = {
            'Authorization': f'Bearer {self.token}',
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        }

        attempt = 0
        backoff = 0.5
        last_exc: Optional[Exception] = None

        timeout = getattr(self, 'request_timeout', None) or self.DEFAULT_TIMEOUT
        max_retries = getattr(self, 'max_retries', self.MAX_RETRIES_ON_429)
        while attempt <= max_retries:
            self._throttle()
            ConsoleApiClient._last_request_ts = time.monotonic()

            try:
                resp = requests.request(
                    method=method,
                    url=url,
                    headers=headers,
                    params=params,
                    json=json_body,
                    timeout=timeout,
                )
            except requests.RequestException as e:
                last_exc = e
                logger.warning(
                    'Console API network error (%s %s): %s', method, url, e
                )
                attempt += 1
                if attempt > max_retries:
                    raise ConsoleApiError(
                        f'Сетевая ошибка при вызове {method} {url}: {e}'
                    ) from e
                time.sleep(backoff)
                backoff *= 2
                continue

            if resp.status_code == 429:
                logger.warning(
                    'Console API 429 Too Many Requests (%s %s), retry #%d in %.1fs',
                    method, url, attempt + 1, backoff
                )
                attempt += 1
                if attempt > max_retries:
                    raise ConsoleApiError(
                        'Console API: превышен лимит запросов (429) после повторов',
                        status_code=429,
                        response_text=resp.text[:500],
                    )
                time.sleep(backoff)
                backoff *= 2
                continue

            if not resp.ok:
                raise ConsoleApiError(
                    f'Console API вернул {resp.status_code} на {method} {url}: '
                    f'{resp.text[:500]}',
                    status_code=resp.status_code,
                    response_text=resp.text,
                )

            if not resp.content:
                return {}

            try:
                return resp.json()
            except ValueError:
                text = (resp.text or '').strip()
                if text.startswith('http'):
                    return {'url': text}
                raise ConsoleApiError(
                    f'Console API вернул не JSON на {method} {url}: {resp.text[:200]}'
                )

        # Сюда не должны попадать, но на всякий случай
        raise ConsoleApiError(
            f'Console API: исчерпаны повторы ({method} {url})',
            response_text=str(last_exc) if last_exc else None,
        )

    # ============================================================
    # 1. Исполнители
    # ============================================================

    def get_contractor_by_phone(self, phone: str) -> Optional[dict]:
        """
        GET /v2/contractors?phone=...
        Возвращает первого контрактора или None.
        Проверку moi_nalog_status делает вызывающая сторона.
        """
        if not phone:
            return None
        data = self._request(
            'GET',
            f'{self.base_acts}/contractors',
            params={'phone': phone},
        )
        return _first_contractor(data)

    # ============================================================
    # 2. Задания (bus/alpha)
    # ============================================================

    @staticmethod
    def _api_id(value):
        """Площадка ищет задание по числу. Строка в ids даёт 403 «Нет доступа»."""
        text = str(value).strip()
        return int(text) if text.isdigit() else text

    @staticmethod
    def task_state(details: dict) -> str:
        if not isinstance(details, dict):
            return ''
        raw = details.get('state_code') or details.get('state') or details.get('status') or ''
        if isinstance(raw, dict):
            raw = raw.get('code') or raw.get('name') or ''
        return str(raw).strip().lower()

    def create_task(
        self,
        *,
        contractor_id: str,
        title: str,
        since_date: str,
        upto_date: str,
        price: int = None,
        estimated_amount: int,
        unit: str = 'час',
        remote_work: bool = True,
        duties: list = None,
        quantity: int = None,
        company_comment: str = None,
        since_time: str = '10:00',
        upto_time: str = '18:00',
        phone: str = None,
    ) -> dict:
        """
        POST /bus/alpha/workflow/platform/tasks
        Черновик. Исполнитель передаётся как приоритетный, без прямого назначения.
        У каждой услуги есть единица измерения — иначе площадка отклонит объём.
        """
        measure = unit or 'час'
        unit_price = int(price or 0)
        qty = int(quantity or 0)
        if qty < 1 and unit_price and estimated_amount:
            qty = max(1, int(int(estimated_amount) / unit_price))
        if qty < 1:
            qty = 1
        if not duties:
            duties = [{
                'title': title,
                'description': title,
                'measure': measure,
                'unit': measure,
                'price': unit_price,
                'quantity': qty,
            }]
        else:
            for duty in duties:
                duty.setdefault('measure', duty.get('unit') or measure)
                duty.setdefault('unit', duty.get('measure') or measure)
                duty.setdefault('description', duty.get('title') or title)
                if not duty.get('quantity'):
                    duty['quantity'] = 1
        payload = {
            'title': title,
            'remote_work': remote_work,
            'since_date': since_date,
            'upto_date': upto_date,
            'since_time': since_time,
            'upto_time': upto_time,
            'payment_type': 'postpay',
            'estimated_amount': int(estimated_amount),
            'duties': duties,
        }
        if contractor_id:
            priority = {'id': self._api_id(contractor_id)}
            if phone:
                priority['phone'] = phone
            payload['contractors'] = [priority]
        if company_comment:
            payload['company_comment'] = company_comment[:500]
        return self._request(
            'POST',
            f'{self.base_tasks}/workflow/platform/tasks',
            json_body=payload,
        )

    def submit_task(self, task_id: str) -> dict:
        """POST /bus/alpha/workflow/tasks/submit — публикация черновика на бирже."""
        details = {}
        try:
            details = self.get_task_details(task_id) or {}
        except ConsoleApiError:
            details = {}
        state = self.task_state(details)
        if state and state not in ('created', 'draft', 'new'):
            return {
                'skipped': True,
                'state': state,
                'message': 'Задание уже не черновик, публиковать его снова не нужно',
            }
        return self._request(
            'POST',
            f'{self.base_tasks}/workflow/tasks/submit',
            json_body={'ids': [self._api_id(task_id)]},
        )

    def get_task_details(self, task_id: str) -> dict:
        """GET /bus/alpha/workflow/tasks/{id}."""
        return self._request(
            'GET',
            f'{self.base_tasks}/workflow/tasks/{task_id}',
        )

    def update_duty_quantity(self, duty_id: str, quantity, price: int = None, duty: dict = None) -> dict:
        """
        PUT /bus/alpha/workflow/duties/{id}.
        Площадка требует единицу измерения в каждом запросе, даже если меняется только объём.
        """
        from decimal import Decimal
        qty = Decimal(str(quantity)).quantize(Decimal('0.01'))
        if qty < 1:
            raise ConsoleApiError('Объём услуги не меньше 1')
        number = int(qty) if qty == qty.to_integral_value() else float(qty)
        source = duty if isinstance(duty, dict) else {}
        measure = source.get('measure') or source.get('unit') or 'час'
        payload: dict[str, Any] = {
            'quantity': number,
            'measure': measure,
            'unit': measure,
        }
        title = source.get('title') or source.get('description')
        if title:
            payload['title'] = title
            payload['description'] = source.get('description') or title
        if price is not None:
            current = int(source.get('price') or 0)
            if int(price) >= current:
                payload['price'] = int(price)
        elif source.get('price') is not None:
            payload['price'] = int(source.get('price') or 0)
        return self._request(
            'PUT',
            f'{self.base_tasks}/workflow/duties/{self._api_id(duty_id)}',
            json_body=payload,
        )

    def accept_task(self, task_id: str) -> dict:
        """POST /bus/alpha/workflow/tasks/accept — компания принимает результат."""
        return self._request(
            'POST',
            f'{self.base_tasks}/workflow/tasks/accept',
            json_body={'ids': [self._api_id(task_id)]},
        )

    def reject_task(self, task_id: str) -> dict:
        """POST /bus/alpha/workflow/tasks/reject — «не выполнено»."""
        return self._request(
            'POST',
            f'{self.base_tasks}/workflow/tasks/reject',
            json_body={'ids': [self._api_id(task_id)]},
        )

    def revoke_task(self, task_id: str) -> dict:
        """POST /bus/alpha/workflow/tasks/revoke — отзыв задания."""
        return self._request(
            'POST',
            f'{self.base_tasks}/workflow/tasks/revoke',
            json_body={'ids': [self._api_id(task_id)]},
        )

    def respond_to_task(self, task_id: str, contractor_id: str) -> dict:
        """Отклик приоритетного исполнителя на опубликованное задание."""
        return self._request(
            'POST',
            f'{self.base_tasks}/workflow/tasks/responses',
            json_body={
                'task_id': self._api_id(task_id),
                'contractor_id': self._api_id(contractor_id),
            },
        )

    def finalize_task(self, task_id: str, act_date: str) -> dict:
        """Акт создаётся только после приёмки результата."""
        details = self.get_task_details(task_id) or {}
        state = self.task_state(details)
        if state in ('finalized', 'act_created'):
            return {'skipped': True, 'state': state, 'message': 'Акт по этому заданию уже создан'}
        if state != 'accepted':
            label = state or 'черновик или опубликованное'
            raise ConsoleApiError(
                f'Акт создаётся только после приёмки результата. Сейчас статус «{label}».',
                status_code=422,
            )
        return self._request(
            'POST',
            f'{self.base_tasks}/workflow/tasks/finalize',
            json_body={
                'ids': [self._api_id(task_id)],
                'date': act_date,
            },
        )

    # ============================================================
    # 3. Акты и номинальный счёт (v2)
    # ============================================================

    def get_nominal_balance(self) -> dict:
        """GET /v2/nominal_account — баланс номинального счёта."""
        return self._request('GET', f'{self.base_acts}/nominal_account')

    def sign_act(self, act_id: str) -> dict:
        """POST /v2/acts/sign — подпись акта компанией (право could_sign)."""
        return self._request(
            'POST',
            f'{self.base_acts}/acts/sign',
            json_body={'ids': [str(act_id)]},
        )

    def get_act_details(self, act_id: str) -> dict:
        """GET /v2/acts/{id} — статус, sign_url, payment, receipt."""
        return self._request('GET', f'{self.base_acts}/acts/{act_id}')

    def pay_act(self, act_id: str) -> dict:
        """POST /v2/acts/autopay — оплата акта (право could_pay)."""
        return self._request(
            'POST',
            f'{self.base_acts}/acts/autopay',
            json_body={'ids': [str(act_id)]},
        )

    def filter_tasks(self, state_code: str = None) -> dict:
        """POST /bus/alpha/workflow/tasks/filter — список заданий компании."""
        body: dict[str, Any] = {}
        if state_code:
            body['state_code'] = state_code
        return self._request(
            'POST',
            f'{self.base_tasks}/workflow/tasks/filter',
            json_body=body,
        )

    def annul_act(self, act_id: str, comment: str) -> dict:
        """POST /v2/acts/annul — аннулирование акта, комментарий обязателен."""
        return self._request(
            'POST',
            f'{self.base_acts}/acts/annul',
            json_body={'ids': [str(act_id)], 'comment': comment},
        )

    def get_act_url(self, act_id: str) -> dict:
        """GET /v2/acts/{id}/url — ссылка на PDF акта."""
        return self._request('GET', f'{self.base_acts}/acts/{act_id}/url')

    def list_acts(
        self,
        *,
        updated_at_from: Optional[int] = None,
        updated_at_to: Optional[int] = None,
        status: Optional[str] = None,
    ) -> dict:
        """
        GET /v2/acts — список актов для опроса.
        updated_at_from/to — Unix timestamp.
        """
        params: dict[str, Any] = {}
        if updated_at_from is not None:
            params['updated_at_from'] = int(updated_at_from)
        if updated_at_to is not None:
            params['updated_at_to'] = int(updated_at_to)
        if status:
            params['status'] = status
        return self._request('GET', f'{self.base_acts}/acts', params=params)

    def health(self) -> dict:
        """GET /v2/health — проверка связи."""
        return self._request('GET', f'{self.base_acts}/health')