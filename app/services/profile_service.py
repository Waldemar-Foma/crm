from app import db
from app.models import User, ChangeRequest, Task
from app.models.enums import TaskStatus
from datetime import datetime
from flask import url_for

class ProfileService:
    
    # Поля, которые можно менять через менеджера (только для учеников)
    MANAGER_EDITABLE_FIELDS = ['grade', 'parent_phone']
    
    # Поля, которые пользователь может менять сам (для всех)
    USER_EDITABLE_FIELDS = ['phone', 'telegram', 'max_id', 'timezone', 'notification_settings']
    
    @staticmethod
    def get_profile(user_id):
        user = User.query.get(user_id)
        if not user:
            return None
        
        # Базовый набор полей для всех
        profile = {
            'id': user.id,
            'full_name': user.full_name,
            'email': user.email,
            'role': user.role,
            'display_id': user.display_id if hasattr(user, 'display_id') else f"{user.role[:2]}{user.id:03d}",
            'phone': user.phone,
            'telegram': user.telegram,
            'max_id': user.max_id,
            'timezone': user.timezone,
            'notification_settings': user.notification_settings,
            'manager_id': user.manager_id,
            'created_at': user.created_at,
            'user_editable': ProfileService.USER_EDITABLE_FIELDS,
        }
        
        # Ролевые поля
        if user.role == 'TUTOR':
            profile['subject'] = user.subject
            profile['hourly_rate'] = user.hourly_rate
        elif user.role == 'STUDENT':
            profile['grade'] = user.grade
            profile['parent_phone'] = user.parent_phone
        
        # Только для учеников показываем, что можно запросить у менеджера
        if user.role == 'STUDENT':
            profile['manager_editable'] = ProfileService.MANAGER_EDITABLE_FIELDS
        else:
            profile['manager_editable'] = []
        
        return profile
    
    @staticmethod
    def update_settings(user_id, data):
        user = User.query.get(user_id)
        if not user:
            raise ValueError("Пользователь не найден")
        
        for field, value in data.items():
            if field in ProfileService.USER_EDITABLE_FIELDS:
                setattr(user, field, value)
            else:
                raise ValueError(f"Поле '{field}' нельзя изменить самостоятельно")
        
        db.session.commit()
        return user
    
    @staticmethod
    def request_change(user_id, field_name, requested_value, reason=None):
        from app.services.notification_service import NotificationService
        
        user = User.query.get(user_id)
        if not user:
            raise ValueError("Пользователь не найден")
        
        if user.role != 'STUDENT':
            raise ValueError("Только ученики могут отправлять запросы на изменение")
        
        if field_name not in ProfileService.MANAGER_EDITABLE_FIELDS:
            raise ValueError(f"Поле '{field_name}' нельзя изменить через менеджера")
        
        existing = ChangeRequest.query.filter_by(
            user_id=user_id,
            field_name=field_name,
            status='pending'
        ).first()
        
        if existing:
            raise ValueError("У вас уже есть активный запрос на это поле")
        
        current_value = getattr(user, field_name, '')
        
        field_names = {
            'grade': 'Класс',
            'parent_phone': 'Телефон родителя'
        }
        field_name_ru = field_names.get(field_name, field_name)
        
        if field_name == 'grade' and current_value is None:
            current_value_display = 'Не указан'
        elif field_name == 'parent_phone' and not current_value:
            current_value_display = 'Не указан'
        else:
            current_value_display = str(current_value) if current_value else 'Не указан'
        
        change_request = ChangeRequest(
            user_id=user_id,
            field_name=field_name,
            field_name_ru=field_name_ru,
            current_value=current_value_display,
            requested_value=requested_value,
            reason=reason,
            manager_id=user.manager_id
        )
        
        db.session.add(change_request)
        db.session.flush()
        
        # Уведомление менеджеру
        if change_request.manager_id:
            NotificationService.send(
                user_id=change_request.manager_id,
                title=f"📩 Запрос на изменение от {user.full_name}",
                message=(
                    f"Пользователь {user.full_name} просит изменить поле '{field_name_ru}' "
                    f"с '{current_value_display}' на '{requested_value}'.\n"
                    f"Причина: {reason or 'не указана'}"
                ),
                type='warning',
                is_sticky=True,
                link=url_for('profile.index', _external=True) + '?tab=requests'
            )
        
        # Задача менеджеру
        if change_request.manager_id:
            task = Task(
                from_user_id=user_id,
                to_user_id=change_request.manager_id,
                title=f"Запрос на изменение {field_name_ru}",
                description=(
                    f"Пользователь {user.full_name} просит изменить {field_name_ru} "
                    f"с '{current_value_display}' на '{requested_value}'.\n"
                    f"Причина: {reason or 'не указана'}"
                ),
                status=TaskStatus.ISSUED.value,
                due_date=None
            )
            db.session.add(task)
            db.session.flush()
            change_request.task_id = task.id
            db.session.commit()
        
        db.session.commit()
        return change_request
    
    @staticmethod
    def review_change_request(request_id, manager_id, action, comment=None):
        request = ChangeRequest.query.get(request_id)
        if not request:
            raise ValueError("Запрос не найден")
        
        if request.status != 'pending':
            raise ValueError("Запрос уже обработан")
        
        request.status = action
        request.reviewed_at = datetime.utcnow()
        request.review_comment = comment
        request.manager_id = manager_id
        
        if request.task_id:
            task = Task.query.get(request.task_id)
            if task:
                if action == 'approved':
                    task.status = TaskStatus.DONE.value
                elif action == 'rejected':
                    task.status = TaskStatus.REVISE.value
                task.done_at = datetime.utcnow()
                db.session.add(task)
        
        if action == 'approved':
            user = User.query.get(request.user_id)
            setattr(user, request.field_name, request.requested_value)
        
        db.session.commit()
        return request