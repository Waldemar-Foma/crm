# app/services/rate_service.py
from app import db
from app.models import RateCard, User, SubjectCatalog

class RateService:
    
    @staticmethod
    def get_rate(tutor_id, work_type, subject_id=None):
        """
        Получить ставку репетитора по виду работы и предмету.
        Правило: ищем первым совпадением сверху вниз по приоритету.
        """
        # Получаем все активные карточки репетитора, отсортированные по position
        cards = RateCard.query.filter_by(
            tutor_id=tutor_id,
            is_active=True
        ).order_by(RateCard.position.asc(), RateCard.id.asc()).all()

        # Первое совпадение сверху вниз. Более точная строка ниже широкой не перебивает её.
        for card in cards:
            work_ok = card.work_type in ('ANY', work_type)
            subject_ok = card.subject_id is None or card.subject_id == subject_id
            if work_ok and subject_ok:
                return card.rate

        return 0
    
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