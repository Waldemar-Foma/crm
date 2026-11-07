from app import db
from app.models.document_acceptance_log import DocumentAcceptanceLog
from app.models.enums import DocumentType
from datetime import datetime
from flask import request


class OfferService:
    """
    Сервис акцепта оферты и правил ИП.
    
    Логи фиксируются в неизменяемой таблице document_acceptance_logs:
    - client_name
    - ip_address
    - user_agent
    - accepted_at
    """
    CURRENT_OFFER_VERSION = '1.0'
    CURRENT_IP_RULES_VERSION = '1.0'

    @staticmethod
    def _get_client_ip():
        """Извлекает IP из заголовков (за прокси) или remote_addr."""
        if request.headers.get('X-Forwarded-For'):
            return request.headers.get('X-Forwarded-For').split(',')[0].strip()
        if request.headers.get('X-Real-IP'):
            return request.headers.get('X-Real-IP')
        return request.remote_addr or '0.0.0.0'

    @staticmethod
    def _get_user_agent():
        return request.headers.get('User-Agent', 'Unknown')[:1000]

    @staticmethod
    def accept_offer_guest(
        lead_id: int,
        client_name: str,
        guest_identifier: str = None
    ):
        """
        Гость подтверждает оферту перед вводным уроком.
        Создаёт 2 записи: OFFER + IP_RULES.
        """
        now = datetime.utcnow()
        ip = OfferService._get_client_ip()
        ua = OfferService._get_user_agent()

        logs = []
        for doc_type, version in [
            (DocumentType.OFFER.value, OfferService.CURRENT_OFFER_VERSION),
            (DocumentType.IP_RULES.value, OfferService.CURRENT_IP_RULES_VERSION),
        ]:
            log = DocumentAcceptanceLog(
                student_id=None,
                lead_id=lead_id,
                guest_identifier=guest_identifier,
                document_type=doc_type,
                document_version=version,
                client_name=client_name,
                ip_address=ip,
                user_agent=ua,
                accepted_at=now
            )
            db.session.add(log)
            logs.append(log)

        db.session.flush()
        return logs

    @staticmethod
    def accept_offer_client(
        student_id: int,
        client_name: str,
        document_types=None
    ):
        """
        Клиент (ученик/родитель) подтверждает оферту при оплате.
        По умолчанию — оба документа.
        """
        if document_types is None:
            document_types = [DocumentType.OFFER.value, DocumentType.IP_RULES.value]

        now = datetime.utcnow()
        ip = OfferService._get_client_ip()
        ua = OfferService._get_user_agent()

        logs = []
        for doc_type in document_types:
            version = (
                OfferService.CURRENT_OFFER_VERSION
                if doc_type == DocumentType.OFFER.value
                else OfferService.CURRENT_IP_RULES_VERSION
            )
            log = DocumentAcceptanceLog(
                student_id=student_id,
                lead_id=None,
                guest_identifier=None,
                document_type=doc_type,
                document_version=version,
                client_name=client_name,
                ip_address=ip,
                user_agent=ua,
                accepted_at=now
            )
            db.session.add(log)
            logs.append(log)

        db.session.flush()
        return logs

    @staticmethod
    def has_guest_accepted(lead_id: int) -> bool:
        """Проверяет, принял ли гость оферту."""
        count = DocumentAcceptanceLog.query.filter_by(lead_id=lead_id).count()
        return count >= 2  # OFFER + IP_RULES

    @staticmethod
    def get_acceptance_history(student_id: int = None, lead_id: int = None):
        """История акцепта документов."""
        query = DocumentAcceptanceLog.query
        if student_id:
            query = query.filter_by(student_id=student_id)
        if lead_id:
            query = query.filter_by(lead_id=lead_id)
        return query.order_by(DocumentAcceptanceLog.accepted_at.desc()).all()