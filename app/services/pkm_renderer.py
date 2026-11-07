from flask import render_template
from app.models import Lesson, StudentSubject


class PkmRenderer:
    """Рендеринг модалок для ПКМ-меню."""
    
    @staticmethod
    def render_edit_lesson(lesson):
        """
        Рендеринг модалки редактирования занятия.
        
        Args:
            lesson: Lesson - объект занятия
        
        Returns:
            dict: данные для ответа
        """
        html = render_template('pkm/modals/edit_lesson.html', lesson=lesson)
        return {
            'success': True,
            'html': html,
            'title': 'Редактировать занятие',
            'action': 'edit_lesson',
            'lesson_id': lesson.id
        }
    
    @staticmethod
    def render_move_lesson(lesson):
        """
        Рендеринг модалки переноса занятия.
        
        Args:
            lesson: Lesson - объект занятия
        
        Returns:
            dict: данные для ответа
        """
        html = render_template('pkm/modals/move_lesson.html', lesson=lesson)
        return {
            'success': True,
            'html': html,
            'title': 'Перенести занятие',
            'action': 'move_lesson',
            'lesson_id': lesson.id
        }
    
    @staticmethod
    def render_cancel_lesson(lesson):
        """
        Рендеринг модалки отмены занятия.
        
        Args:
            lesson: Lesson - объект занятия
        
        Returns:
            dict: данные для ответа
        """
        html = render_template('pkm/modals/cancel_lesson.html', lesson=lesson)
        return {
            'success': True,
            'html': html,
            'title': 'Отменить занятие',
            'action': 'cancel_lesson',
            'lesson_id': lesson.id
        }
    
    @staticmethod
    def render_close_lesson(lesson):
        """
        Рендеринг модалки закрытия занятия.
        
        Args:
            lesson: Lesson - объект занятия
        
        Returns:
            dict: данные для ответа
        """
        html = render_template('pkm/modals/close_lesson.html', lesson=lesson)
        return {
            'success': True,
            'html': html,
            'title': 'Закрыть занятие',
            'action': 'close_lesson',
            'lesson_id': lesson.id
        }
    
    @staticmethod
    def render_add_lesson(user, student_id=None, date=None):
        """
        Рендеринг модалки создания занятия.
        
        Args:
            user: User - текущий пользователь
            student_id: int - ID ученика (опционально)
            date: str - дата (опционально)
        
        Returns:
            dict: данные для ответа
        """
        # Получаем список учеников с предметами
        from app.models import StudentSubject
        from app.models.enums import Role
        
        if user.role == Role.TUTOR.value:
            subjects = StudentSubject.query.filter_by(tutor_id=user.id).all()
        elif user.role == Role.DIRECTOR.value:
            subjects = StudentSubject.query.all()
        else:
            subjects = []
        
        html = render_template(
            'pkm/modals/add_lesson.html',
            subjects=subjects,
            student_id=student_id,
            date=date
        )
        
        return {
            'success': True,
            'html': html,
            'title': 'Создать занятие',
            'action': 'add_lesson'
        }
    
    @staticmethod
    def render_metric_details(metric, value):
        """
        Рендеринг модалки деталей метрики.
        
        Args:
            metric: str - ключ метрики
            value: str - значение метрики
        
        Returns:
            dict: данные для ответа
        """
        from app.utils.metric_descriptions import get_metric_description
        
        description = get_metric_description(metric)
        html = render_template(
            'pkm/modals/metric_details.html',
            metric=metric,
            value=value,
            description=description
        )
        
        return {
            'success': True,
            'html': html,
            'title': metric,
            'action': 'metric_details'
        }