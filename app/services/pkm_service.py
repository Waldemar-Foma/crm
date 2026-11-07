from datetime import datetime, timedelta
from app import db
from app.models import Lesson, Lead, Student, StudentSubject, User
from app.models.enums import (
    LessonOutcome, LeadStatus, LeadOutcome, Role, StudentStatus
)
from app.services.balance_service import BalanceService


class PkmService:
    """Сервис для обработки действий ПКМ-меню."""

    # ============================================
    # ДЕЙСТВИЯ С ЗАЯВКАМИ
    # ============================================

    @staticmethod
    def fix_lead(lead_id, user):
        """Зафиксировать заявку."""
        lead = Lead.query.get(lead_id)
        if not lead:
            raise ValueError('Заявка не найдена')

        if user.role not in [Role.MANAGER.value, Role.DIRECTOR.value]:
            raise PermissionError('Доступ запрещён')

        if lead.manager_id != user.id and user.role != Role.DIRECTOR.value:
            raise PermissionError('Заявка не принадлежит менеджеру')

        if lead.is_fixed:
            raise ValueError('Заявка уже зафиксирована')

        lead.is_fixed = True
        lead.fixed_at = datetime.utcnow()
        lead.fixed_by = user.id

        db.session.commit()

        return {
            'success': True,
            'message': 'Заявка зафиксирована',
            'reload': True
        }

    @staticmethod
    def convert_lead(lead_id, user):
        """Конвертировать заявку в ученика."""
        lead = Lead.query.get(lead_id)
        if not lead:
            raise ValueError('Заявка не найдена')

        if user.role not in [Role.MANAGER.value, Role.DIRECTOR.value]:
            raise PermissionError('Доступ запрещён')

        if lead.manager_id != user.id and user.role != Role.DIRECTOR.value:
            raise PermissionError('Заявка не принадлежит менеджеру')

        if not lead.is_fixed:
            raise ValueError('Заявка не зафиксирована')

        if lead.trial_status != LeadStatus.TRIAL_CONDUCTED.value:
            raise ValueError('Требуется проведённое пробное')

        if lead.outcome != LeadOutcome.AGREED.value:
            raise ValueError('Требуется итог "Согласились"')

        if lead.student:
            raise ValueError('Заявка уже перенесена')

        # Делегируем в BalanceService
        student = BalanceService.create_student_from_lead(lead, user.id)

        # Генерируем ManagerInviteCode
        from app.models.manager_code import ManagerInviteCode
        invite_code = ManagerInviteCode.generate_code(manager_id=user.id)
        invite_code.student_id = student.id
        db.session.add(invite_code)

        # Создаём аккаунт STUDENT
        from werkzeug.security import generate_password_hash
        student_user = User.query.filter_by(student_id=student.id, role=Role.STUDENT.value).first()
        if not student_user:
            student_user = User(
                email=f'student_{student.id}@crm.local',
                password_hash=generate_password_hash('changeme'),
                full_name=student.full_name,
                role=Role.STUDENT.value,
                student_id=student.id,
                is_active=True
            )
            db.session.add(student_user)

        db.session.commit()

        return {
            'success': True,
            'message': 'Ученик создан!',
            'reload': True,
            'student_id': student.id,
            'family_code': student.family_access_code,
            'invite_code': invite_code.code
        }

    # ============================================
    # ДЕЙСТВИЯ СО СЧЕТАМИ → УДАЛЕНЫ (заменены на TochkaService)
    # ============================================

    # ============================================
    # ДЕЙСТВИЯ С МЕТРИКАМИ
    # ============================================

    @staticmethod
    def get_metric_details(metric, value):
        from app.utils.metric_descriptions import get_metric_description
        return {
            'success': True,
            'metric': metric,
            'value': value,
            'description': get_metric_description(metric)
        }

    @staticmethod
    def copy_metric(name, value):
        if not value or value == '—' or value == '':
            raise ValueError('Нет данных для копирования')
        return {
            'success': True,
            'message': 'Скопировано в буфер обмена',
            'text': f"{name}: {value}"
        }

    @staticmethod
    def export_metric(metric, value, name, user, referrer):
        export_data = {
            'metric': metric,
            'value': value,
            'name': name,
            'url': referrer,
            'timestamp': datetime.utcnow().isoformat(),
            'user': user.full_name
        }
        filename = f"metric_{metric}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
        return {
            'success': True,
            'export_data': export_data,
            'filename': filename
        }

    @staticmethod
    def copy_text(text):
        if not text:
            raise ValueError('Нет текста для копирования')
        return {
            'success': True,
            'message': 'Скопировано в буфер обмена',
            'text': text
        }