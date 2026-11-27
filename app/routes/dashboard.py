from flask import Blueprint, render_template, redirect, url_for, flash
from flask_login import login_required, current_user
from app import db
from app.services.analytics_service import AnalyticsService
from app.models import Role, Student, User

dashboard_bp = Blueprint('dashboard', __name__)

@dashboard_bp.route('/')
@login_required
def index():
    service = AnalyticsService()
    
    role = current_user.role
    family_code = None
    
    if role == Role.DIRECTOR.value:
        data = service.get_director_dashboard()
        template = 'dashboard/director.html'
    elif role == Role.MANAGER.value:
        data = service.get_manager_dashboard(current_user.id)
        template = 'dashboard/manager.html'
    elif role == Role.TUTOR.value:
        data = service.get_tutor_dashboard(current_user.id)
        try:
            from app.services.console_service import ConsoleService
            data['console_offers'] = ConsoleService.offers_for_tutor(current_user)
        except Exception:
            data['console_offers'] = []
        template = 'dashboard/tutor.html'
    elif role == Role.STUDENT.value:
        student = None
        if current_user.student_id:
            student = Student.query.get(current_user.student_id)
        if not student:
            student = Student.query.filter_by(email=current_user.email).first()
        if student:
            data = service.get_student_dashboard(student.id)
            if not User.query.filter_by(student_id=student.id, role=Role.PARENT.value).first():
                if not student.family_access_code or not student.is_family_code_valid():
                    student.generate_family_code()
                    db.session.commit()
            if student.is_family_code_valid():
                family_code = student.family_access_code
        else:
            data = {}
        template = 'dashboard/student.html'
    elif role == Role.PARENT.value:
        if current_user.student_id:
            data = service.get_student_dashboard(current_user.student_id)
        else:
            data = {}
        template = 'dashboard/parent.html'
    elif role == Role.HR.value:
        data = service.get_hr_dashboard(current_user.id)
        template = 'dashboard/hr.html'
    elif role == Role.GUEST.value:
        data = service.get_guest_dashboard(current_user.id)
        template = 'guest/dashboard.html'
    else:
        data = service.get_director_dashboard()
        template = 'dashboard/director.html'
    
    return render_template(template,
                         current_user=current_user,
                         data=data,
                         family_code=family_code)