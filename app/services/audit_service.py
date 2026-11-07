from app import db
from app.models.audit_log import AuditLog
from app.models.enums import AuditAction
from datetime import datetime


class AuditValidationError(ValueError):
    """Ошибка валидации аудита (reason < 30 символов)."""
    pass


class AuditService:
    """
    Системный аудит критических действий.
    
    ИНВАРИАНТ: reason >= 30 символов, иначе — исключение.
    """
    MIN_REASON_LENGTH = 30

    @staticmethod
    def log(
        user_id: int,
        action: str,
        entity_type: str,
        entity_id: int,
        reason: str,
        old_value: str = None,
        new_value: str = None
    ) -> AuditLog:
        """
        Записать действие в AuditLog.
        
        Raises:
            AuditValidationError: если reason < 30 символов
        """
        if not reason or len(reason.strip()) < AuditService.MIN_REASON_LENGTH:
            raise AuditValidationError(
                f'Причина должна быть не менее {AuditService.MIN_REASON_LENGTH} символов. '
                f'Получено: {len(reason.strip()) if reason else 0}'
            )

        log = AuditLog(
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            old_value=old_value,
            new_value=new_value,
            reason=reason.strip()
        )
        db.session.add(log)
        db.session.flush()
        return log

    # ============================================================
    # Обёртки для 6 критических действий из ТЗ
    # ============================================================

    @staticmethod
    def log_unfix_lead(user_id, lead_id, reason, old_fixed=True, new_fixed=False):
        """Снятие фиксации заявки."""
        return AuditService.log(
            user_id=user_id,
            action=AuditAction.UNFIX_LEAD.value,
            entity_type='Lead',
            entity_id=lead_id,
            reason=reason,
            old_value=f'is_fixed={old_fixed}',
            new_value=f'is_fixed={new_fixed}'
        )

    @staticmethod
    def log_rollback_lesson(user_id, lesson_id, reason, old_outcome, new_outcome='None'):
        """Откат закрытия занятия."""
        return AuditService.log(
            user_id=user_id,
            action=AuditAction.ROLLBACK_LESSON.value,
            entity_type='Lesson',
            entity_id=lesson_id,
            reason=reason,
            old_value=f'outcome={old_outcome}',
            new_value=f'outcome={new_outcome}'
        )

    @staticmethod
    def log_rate_price_change(user_id, entity_type, entity_id, reason, old_value, new_value):
        """Изменение ставки/цены."""
        return AuditService.log(
            user_id=user_id,
            action=AuditAction.RATE_PRICE_CHANGE.value,
            entity_type=entity_type,
            entity_id=entity_id,
            reason=reason,
            old_value=old_value,
            new_value=new_value
        )

    @staticmethod
    def log_student_status_manual(user_id, student_id, reason, old_status, new_status):
        """Ручное изменение статуса ученика."""
        return AuditService.log(
            user_id=user_id,
            action=AuditAction.STUDENT_STATUS_MANUAL.value,
            entity_type='Student',
            entity_id=student_id,
            reason=reason,
            old_value=f'status={old_status}',
            new_value=f'status={new_status}'
        )

    @staticmethod
    def log_payout_batch_start(user_id, batch_id, reason, total_amount, tutors_count):
        """Запуск пачки выплат в Консоль.Про."""
        return AuditService.log(
            user_id=user_id,
            action=AuditAction.PAYOUT_BATCH_START.value,
            entity_type='ConsolePayoutBatch',
            entity_id=batch_id,
            reason=reason,
            old_value=None,
            new_value=f'total={total_amount}, tutors={tutors_count}'
        )

    @staticmethod
    def log_employee_reassign(user_id, entity_type, entity_id, reason, old_value, new_value):
        """Переназначение сотрудника."""
        return AuditService.log(
            user_id=user_id,
            action=AuditAction.EMPLOYEE_REASSIGN.value,
            entity_type=entity_type,
            entity_id=entity_id,
            reason=reason,
            old_value=old_value,
            new_value=new_value
        )