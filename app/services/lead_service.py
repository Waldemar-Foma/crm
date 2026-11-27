from app import db
from app.models.lead import Lead
from app.models.enums import LeadStatus, LeadOutcome, LeadTariff
from app.services.rate_service import RateService
from datetime import datetime


class LeadService:
    """
    Сервис для работы с заявками.
    
    Вся бизнес-логика создания/конвертации заявки — здесь.
    """

    @staticmethod
    def create_lead(
        manager_id: int,
        tutor_id: int,
        subject_id: int,
        student_name: str,
        work_type: str,
        client_price: int,
        tariff: str = LeadTariff.RESPONSE.value,
        tariff_cost: int = None,
        student_phone: str = None,
        parent_name: str = None,
        parent_phone: str = None,
        student_messenger: str = None,
        parent_messenger: str = None,
        who_pays: str = None,
        trial_date: datetime = None,
        mode: str = 'FROM_IP',
        tutor_display_name: str = None
    ) -> Lead:
        """
        Создаёт заявку с расчётом ставки репетитора.
        
        Raises:
            ValueError: если ставка репетитора не настроена
        """
        rate_info = RateService.describe_rate(tutor_id, work_type, subject_id)
        tutor_rate = rate_info['rate']
        if tutor_rate <= 0:
            raise ValueError(rate_info['label'])

        lead = Lead(
            manager_id=manager_id,
            tutor_id=tutor_id,
            subject_id=subject_id,
            student_name=student_name,
            student_phone=student_phone,
            parent_name=parent_name,
            parent_phone=parent_phone,
            student_messenger=student_messenger,
            parent_messenger=parent_messenger,
            who_pays=who_pays,
            work_type=work_type,
            tariff=tariff,
            tariff_cost=tariff_cost,
            client_price=client_price,
            tutor_rate_snapshot=tutor_rate,
            spread=client_price - tutor_rate,
            trial_date=trial_date,
            mode=mode,
            tutor_display_name=tutor_display_name,
            trial_status=LeadStatus.NEW.value,
            outcome=LeadOutcome.PENDING.value
        )

        db.session.add(lead)
        db.session.flush()
        return lead