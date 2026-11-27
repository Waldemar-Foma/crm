# app/routes/auth.py
from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

from app import db
from app.models import User, Student
from app.models.enums import Role
from app.utils.csrf import CSRFProtection

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard.index'))
    
    error = None
    
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        if not email or not password:
            error = 'Заполните все поля'
            return render_template('auth/login.html', error=error)
        
        user = User.query.filter_by(email=email).first()
        
        if user and check_password_hash(user.password_hash, password) and user.is_active:
            login_user(user, remember=request.form.get('remember', False))
            flash('Добро пожаловать!', 'success')
            return redirect(url_for('dashboard.index'))
        else:
            error = 'Неверный email или пароль'
    
    return render_template('auth/login.html', error=error)

@auth_bp.route('/parent', methods=['GET', 'POST'])
@CSRFProtection.require_csrf
def register_parent():
    """Родитель вводит код ученика и заполняет свой профиль."""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard.index'))

    code = (request.values.get('code') or '').strip().upper()
    error = None
    student = None
    if code:
        student = Student.query.filter_by(family_access_code=code).first()
        if not student or not student.is_family_code_valid():
            student = None
            error = 'Код не найден или срок его действия истёк'

    if request.method == 'POST' and request.form.get('full_name'):
        if not student:
            error = error or 'Сначала введите код ученика'
        else:
            existing = User.query.filter_by(
                student_id=student.id, role=Role.PARENT.value
            ).first()
            full_name = (request.form.get('full_name') or '').strip()
            email = (request.form.get('email') or '').strip().lower()
            phone = (request.form.get('phone') or '').strip()
            password = request.form.get('password') or ''
            if existing:
                error = 'К этому ученику родитель уже подключён'
            elif not full_name or not email or len(password) < 6:
                error = 'Заполните имя, email и пароль не короче 6 символов'
            elif User.query.filter_by(email=email).first():
                error = 'Такой email уже занят'
            else:
                parent = User(
                    email=email,
                    password_hash=generate_password_hash(password),
                    full_name=full_name,
                    role=Role.PARENT.value,
                    phone=phone or None,
                    student_id=student.id,
                    is_active=True,
                )
                student.family_code_expires_at = datetime.utcnow()
                db.session.add(parent)
                db.session.commit()
                login_user(parent)
                flash('Профиль родителя создан', 'success')
                return redirect(url_for('dashboard.index'))

    return render_template(
        'auth/parent.html',
        code=code,
        student=student,
        error=error,
    )


@auth_bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Вы вышли из системы', 'info')
    return redirect(url_for('auth.login'))