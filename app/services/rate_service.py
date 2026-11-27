# app/services/rate_service.py
from app import db
from app.models import RateCard, User, TutorSubject

class RateService:

    @staticmethod
    def _as_int(value):
        if value is None or value == '':
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def tutors_for(user):
        """Репетиторы, которых этот пользователь может назначать."""
        query = User.query.filter_by(role='TUTOR', is_active=True)
        if getattr(user, 'role', None) == 'MANAGER':
            query = query.filter_by(manager_id=user.id)
        return query.order_by(User.full_name.asc()).all()

    @staticmethod
    def describe_rate(tutor_id, work_type, subject_id=None):
        """
        Ставка для пары «предмет + вид работы».
        Сначала строка карты (первое совпадение сверху вниз),
        затем ставка предмета, затем базовая ставка репетитора.
        """
        tutor_id = RateService._as_int(tutor_id)
        subject_id = RateService._as_int(subject_id)
        work_type = str(work_type or '').strip()
        empty = {
            'rate': 0,
            'source': None,
            'label': 'Ставка не задана: нет строки в карте, ставки предмета и базовой ставки',
        }
        if not tutor_id or not work_type:
            return empty

        cards = RateCard.query.filter_by(
            tutor_id=tutor_id,
            is_active=True,
        ).order_by(RateCard.position.asc(), RateCard.id.asc()).all()
        for card in cards:
            work_ok = str(card.work_type) in ('ANY', work_type)
            subject_ok = card.subject_id is None or card.subject_id == subject_id
            if work_ok and subject_ok and int(card.rate or 0) > 0:
                return {'rate': int(card.rate), 'source': 'card', 'label': 'Карта ставок'}

        if subject_id:
            row = TutorSubject.query.filter_by(
                tutor_id=tutor_id,
                subject_id=subject_id,
                is_active=True,
            ).first()
            if row and int(row.hourly_rate or 0) > 0:
                return {
                    'rate': int(row.hourly_rate),
                    'source': 'subject',
                    'label': 'Ставка предмета',
                }

        tutor = User.query.get(tutor_id)
        if tutor and int(tutor.hourly_rate or 0) > 0:
            return {
                'rate': int(tutor.hourly_rate),
                'source': 'base',
                'label': 'Базовая ставка репетитора',
            }
        return empty

    @staticmethod
    def get_rate(tutor_id, work_type, subject_id=None):
        """Сумма ставки в рублях за час. 0 — ставка нигде не задана."""
        return RateService.describe_rate(tutor_id, work_type, subject_id)['rate']
    
    @staticmethod
    def create_rate_card(tutor_id, work_type, subject_id, rate, position=None):
        """Создать карточку ставки."""
        if position is None:
            # Автоматически определяем позицию
            max_position = db.session.query(db.func.max(RateCard.position)).filter_by(
                tutor_id=tutor_id
            ).scalar() or 0
            position = max_position + 1
        
        card = RateCard(
            tutor_id=tutor_id,
            work_type=work_type,
            subject_id=subject_id,
            rate=rate,
            position=position
        )
        db.session.add(card)
        db.session.commit()
        return card
    
    @staticmethod
    def update_rate_card(rate_card_id, new_rate):
        """Обновить ставку в карточке."""
        card = RateCard.query.get(rate_card_id)
        if card:
            card.rate = new_rate
            db.session.commit()
        return card
    
    @staticmethod
    def get_cards_for_tutor(tutor_id):
        """Получить все карточки ставок репетитора."""
        return RateCard.query.filter_by(
            tutor_id=tutor_id,
            is_active=True
        ).order_by(RateCard.position.asc()).all()