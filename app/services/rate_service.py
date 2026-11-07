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
        ).order_by(RateCard.position.asc()).all()
        
        # Ищем точное совпадение по work_type и subject_id
        for card in cards:
            if card.work_type == work_type and card.subject_id == subject_id:
                return card.rate
        
        # Ищем совпадение по work_type, любой предмет
        for card in cards:
            if card.work_type == work_type and card.subject_id is None:
                return card.rate
        
        # Ищем совпадение по subject_id, любой вид работы
        for card in cards:
            if card.subject_id == subject_id and card.work_type == 'ANY':
                return card.rate
        
        # Ищем ANY + ANY
        for card in cards:
            if card.work_type == 'ANY' and card.subject_id is None:
                return card.rate
        
        return 0  # Ставка не найдена
    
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