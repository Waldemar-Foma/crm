from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash
from flask_login import login_required, current_user
from app import db
from app.models import Task, User
from app.models.enums import TaskStatus
from datetime import datetime
from app.services.notification_service import NotificationService


tasks_bp = Blueprint('tasks', __name__)

@tasks_bp.route('/')
@login_required
def list_tasks():
    # Получаем задачи для текущего пользователя
    tasks = Task.query.filter(
        (Task.to_user_id == current_user.id) | (Task.from_user_id == current_user.id)
    ).order_by(Task.created_at.desc()).all()
    
    # Для создания задачи нужен список пользователей
    users = User.query.filter(User.is_active == True).all()
    
    return render_template('tasks/list.html', 
                         tasks=tasks, 
                         users=users,
                         now=datetime.utcnow())

@tasks_bp.route('/<int:task_id>')
@login_required
def view_task(task_id):
    task = Task.query.get_or_404(task_id)
    
    # Проверяем, что пользователь имеет доступ к задаче
    if task.to_user_id != current_user.id and task.from_user_id != current_user.id:
        flash('У вас нет доступа к этой задаче', 'danger')
        return redirect(url_for('tasks.list_tasks'))
    
    return render_template('tasks/detail.html', 
                         task=task,
                         now=datetime.utcnow())

@tasks_bp.route('/create', methods=['POST'])
@login_required
def create_task():
    title = request.form.get('title')
    to_user_id = request.form.get('to_user_id')
    description = request.form.get('description', '')
    due_date = request.form.get('due_date')
    
    if not title or not to_user_id:
        flash('Заполните обязательные поля', 'danger')
        return redirect(url_for('tasks.list_tasks'))
    
    task = Task(
        from_user_id=current_user.id,
        to_user_id=int(to_user_id),
        title=title,
        description=description,
        status=TaskStatus.ISSUED.value,
        due_date=datetime.strptime(due_date, '%Y-%m-%d') if due_date else None
    )
    
    db.session.add(task)
    db.session.flush()  # Чтобы получить task.id
    
    # 👇 СОЗДАЁМ ЛИПКОЕ УВЕДОМЛЕНИЕ
    NotificationService.send_task_notification(task.id)
    
    db.session.commit()
    
    flash('Задача создана', 'success')
    return redirect(url_for('tasks.list_tasks'))

@tasks_bp.route('/<int:task_id>/submit', methods=['POST'])
@login_required
def submit_task(task_id):
    task = Task.query.get_or_404(task_id)
    
    if task.to_user_id != current_user.id:
        flash('Вы не можете выполнить эту задачу', 'danger')
        return redirect(url_for('tasks.list_tasks'))
    
    report = request.form.get('report', '')
    task.status = TaskStatus.SUBMITTED.value
    task.submitted_report = report
    task.submitted_at = datetime.utcnow()
    
    db.session.commit()
    
    NotificationService.send(
        user_id=task.from_user_id,
        title="Задача сдана на проверку",
        message=f"Исполнитель {current_user.full_name} сдал задачу '{task.title}' с отчётом.",
        type='info',
        is_sticky=False,
        link=url_for('tasks.view_task', task_id=task.id)
    )
    
    flash('Задача отмечена как выполненная', 'success')
    return redirect(url_for('tasks.view_task', task_id=task.id))

@tasks_bp.route('/<int:task_id>/accept', methods=['POST'])
@login_required
def accept_task(task_id):
    task = Task.query.get_or_404(task_id)
    
    if task.from_user_id != current_user.id:
        flash('Вы не можете принять эту задачу', 'danger')
        return redirect(url_for('tasks.list_tasks'))
    
    task.status = TaskStatus.ACCEPTED.value
    task.done_at = datetime.utcnow()
    
    db.session.commit()
    
    flash('Задача принята', 'success')
    return redirect(url_for('tasks.view_task', task_id=task.id))

@tasks_bp.route('/<int:task_id>/revise', methods=['POST'])
@login_required
def revise_task(task_id):
    task = Task.query.get_or_404(task_id)
    
    if task.from_user_id != current_user.id:
        flash('Вы не можете отправить на доработку', 'danger')
        return redirect(url_for('tasks.list_tasks'))
    
    comment = request.form.get('comment', '')
    task.status = TaskStatus.REVISE.value
    task.review_comment = comment
    
    db.session.commit()
    
    flash('Задача отправлена на доработку', 'warning')
    return redirect(url_for('tasks.view_task', task_id=task.id))