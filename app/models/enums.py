from enum import Enum


class Role(str, Enum):
    DIRECTOR = "DIRECTOR"
    MANAGER = "MANAGER"
    TUTOR = "TUTOR"
    STUDENT = "STUDENT"
    GUEST = "GUEST"
    HR = "HR"
    PARENT = "PARENT"


class WorkType(str, Enum):
    EGE = "EGE"
    OGE = "OGE"
    PROGRESS = "PROGRESS"
    CONTROL = "CONTROL"
    VPR = "VPR"
    ENTRY = "ENTRY"


class Messenger(str, Enum):
    TELEGRAM = "TELEGRAM"
    MAX = "MAX"
    OTHER = "OTHER"


class LeadStatus(str, Enum):
    NEW = "NEW"
    TRIAL_SCHEDULED = "TRIAL_SCHEDULED"
    TRIAL_CONDUCTED = "TRIAL_CONDUCTED"
    TRIAL_NOT_CONDUCTED = "TRIAL_NOT_CONDUCTED"


class LeadOutcome(str, Enum):
    PENDING = "PENDING"
    AGREED = "AGREED"
    REFUSED = "REFUSED"


class LeadTariff(str, Enum):
    RESPONSE = "RESPONSE"
    COMMISSION = "COMMISSION"


class LessonOutcome(str, Enum):
    CONDUCTED = "CONDUCTED"
    CHARGED = "CHARGED"
    CUSTOM = "CUSTOM"
    CANCELLED = "CANCELLED"


class StudentStatus(str, Enum):
    NEW = "NEW"
    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"
    ARCHIVED = "ARCHIVED"

class HomeworkStatus(str, Enum):
    ISSUED = "ISSUED"
    SUBMITTED = "SUBMITTED"
    CHECKED = "CHECKED"
    REVISE = "REVISE"


class TaskStatus(str, Enum):
    ISSUED = "ISSUED"
    VIEWED = "VIEWED"
    ACCEPTED = "ACCEPTED"
    SUBMITTED = "SUBMITTED"
    REVISE = "REVISE"
    DONE = "DONE"


# ============================================================
# НОВЫЕ ENUM'ы (ТЗ v2)
# ============================================================

class PayoutStatus(str, Enum):
    """Статус выплаты репетитору за урок."""
    PENDING = "PENDING"      # Урок не закрыт или не оплачен
    FROZEN = "FROZEN"        # Проведён и оплачен, в недельной заморозке
    AVAILABLE = "AVAILABLE"  # Разморожен в понедельник, готов к выводу
    PAID = "PAID"            # Выплачен через Консоль.Про


class ConsoleTaskStatus(str, Enum):
    """Статус задания в Консоль.Про."""
    RESERVED = "RESERVED"    # Бронь понедельника (1 занятие)
    CONFIRMED = "CONFIRMED"  # Подтверждено ровно 1 занятие
    EXPANDED = "EXPANDED"    # Создана пачка на N > 1 занятий
    CANCELLED = "CANCELLED"  # Аннулировано (0 занятий)
    PAID = "PAID"            # Средства отправлены исполнителю


class ConsoleBatchStatus(str, Enum):
    """Статус пачки выплат."""
    DRAFT = "DRAFT"
    APPROVED = "APPROVED"
    PAID = "PAID"
    CANCELLED = "CANCELLED"


class AuditAction(str, Enum):
    """Критические действия, требующие аудита (reason >= 30)."""
    UNFIX_LEAD = "UNFIX_LEAD"
    ROLLBACK_LESSON = "ROLLBACK_LESSON"
    RATE_PRICE_CHANGE = "RATE_PRICE_CHANGE"
    STUDENT_STATUS_MANUAL = "STUDENT_STATUS_MANUAL"
    PAYOUT_BATCH_START = "PAYOUT_BATCH_START"
    EMPLOYEE_REASSIGN = "EMPLOYEE_REASSIGN"


class DocumentType(str, Enum):
    """Типы документов для журнала акцепта."""
    OFFER = "OFFER"            # Публичная оферта
    IP_RULES = "IP_RULES"      # Правила оказания услуг ИП


class TochkaOperationType(str, Enum):
    """Тип операции в Точка Банке."""
    REPLENISHMENT = "REPLENISHMENT"      # Пополнение баланса
    LESSON_PAYMENT = "LESSON_PAYMENT"    # Оплата конкретных уроков


class TochkaPaymentStatus(str, Enum):
    """Статус платежа в Точка Банке."""
    PENDING = "PENDING"
    PAID = "PAID"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"


class InvoiceStatus(str, Enum):
    """Статус счёта клиенту."""
    CREATED = "CREATED"
    PAID = "PAID"
    EXPIRED = "EXPIRED"
    REISSUED = "REISSUED"