from functools import wraps
from flask import jsonify, abort
from flask_login import current_user
from app.models import Role

def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(401)
            
            if current_user.role not in roles:
                abort(403)
            
            return f(*args, **kwargs)
        
        return decorated_function
    
    return decorator


def director_required(f):
    """Только для руководителя."""
    return role_required(Role.DIRECTOR.value)(f)


def manager_required(f):
    """Только для менеджера."""
    return role_required(Role.MANAGER.value, Role.DIRECTOR.value)(f)


def tutor_required(f):
    """Только для репетитора."""
    return role_required(Role.TUTOR.value, Role.DIRECTOR.value)(f)


def student_required(f):
    """Только для ученика."""
    return role_required(Role.STUDENT.value)(f)


def parent_required(f):
    """Только для родителя."""
    return role_required(Role.PARENT.value)(f)


def hr_required(f):
    """Только для HR."""
    return role_required(Role.HR.value, Role.DIRECTOR.value)(f)


def guest_required(f):
    """Только для гостя."""
    return role_required(Role.GUEST.value)(f)


def student_or_parent_required(f):
    """Для ученика или родителя."""
    return role_required(Role.STUDENT.value, Role.PARENT.value)(f)


def owns_data(model, user_id_field='user_id', user_id=None):
    """
    Проверяет, что текущий пользователь владеет данными.
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(401)
            
            # Для руководителя — доступ ко всему
            if current_user.role == Role.DIRECTOR.value:
                return f(*args, **kwargs)
            
            # Определяем ID пользователя
            owner_id = user_id
            if not owner_id:
                # Ищем в kwargs
                for key in ['user_id', 'id', 'student_id', 'tutor_id']:
                    if key in kwargs:
                        owner_id = kwargs[key]
                        break
            
            if not owner_id:
                abort(403)
            
            # Проверяем принадлежность
            if hasattr(model, 'query'):
                instance = model.query.get(owner_id)
                if instance:
                    # Получаем поле пользователя
                    if hasattr(instance, user_id_field):
                        if getattr(instance, user_id_field) != current_user.id:
                            abort(403)
            
            return f(*args, **kwargs)
        
        return decorated_function
    
    return decorator


def can_access_student(student_id):
    """
    Проверяет, что текущий пользователь имеет доступ к ученику.
    """
    from app.models import Student, StudentSubject
    
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(401)
            
            # Руководитель — доступ ко всему
            if current_user.role == Role.DIRECTOR.value:
                return f(*args, **kwargs)
            
            # Менеджер — только свои ученики
            if current_user.role == Role.MANAGER.value:
                student = Student.query.get(student_id)
                if not student or student.manager_id != current_user.id:
                    abort(403)
                return f(*args, **kwargs)
            
            # Репетитор — только ученики по своим предметам
            if current_user.role == Role.TUTOR.value:
                has_subject = StudentSubject.query.filter_by(
                    student_id=student_id,
                    tutor_id=current_user.id
                ).first()
                if not has_subject:
                    abort(403)
                return f(*args, **kwargs)
            
            if current_user.role in (Role.PARENT.value, Role.STUDENT.value):
                if current_user.student_id != student_id:
                    abort(403)
                return f(*args, **kwargs)
            
            abort(403)
        
        return decorated_function
    
    return decorator


def user_can_access_student(user, student_id: int) -> bool:
    """Серверная проверка принадлежности ученика. Не доверяет подмене id."""
    from app.models import Student, StudentSubject

    if not user or not getattr(user, 'is_authenticated', False):
        return False
    student = Student.query.get(student_id)
    if not student:
        return False
    role = user.role
    if role == Role.DIRECTOR.value:
        return True
    if role == Role.MANAGER.value:
        return student.manager_id == user.id
    if role == Role.TUTOR.value:
        return StudentSubject.query.filter_by(
            student_id=student_id, tutor_id=user.id
        ).first() is not None
    if role in (Role.STUDENT.value, Role.PARENT.value):
        return user.student_id == student_id
    return False


def can_access_lesson(lesson_id):
    """
    Проверяет, что текущий пользователь имеет доступ к занятию.
    """
    from app.models import Lesson
    
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(401)
            
            # Руководитель — доступ ко всему
            if current_user.role == Role.DIRECTOR.value:
                return f(*args, **kwargs)
            
            lesson = Lesson.query.get(lesson_id)
            if not lesson:
                abort(404)
            
            # Репетитор — только свои занятия
            if current_user.role == Role.TUTOR.value:
                if lesson.tutor_id != current_user.id:
                    abort(403)
                return f(*args, **kwargs)
            
            # Ученик и родитель — только связанное учебное дело
            if current_user.role in (Role.STUDENT.value, Role.PARENT.value):
                if not current_user.student_id or lesson.student_id != current_user.student_id:
                    abort(403)
                return f(*args, **kwargs)

            if current_user.role == Role.MANAGER.value:
                from app.models import Student
                student = Student.query.get(lesson.student_id) if lesson.student_id else None
                if not student or student.manager_id != current_user.id:
                    abort(403)
                return f(*args, **kwargs)
            
            abort(403)
        
        return decorated_function
    
    return decorator