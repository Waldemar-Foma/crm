from flask import Blueprint, render_template, request, flash, redirect, url_for, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import Lead, User, SubjectCatalog, Student
from app.services.guest_service import GuestService
from app.services.rate_service import RateService
from app.models.enums import LeadStatus, LeadOutcome
from datetime import datetime
from app.utils.datetime_utils import DateTimeUtils

leads_bp = Blueprint('leads', __name__)


def _clean_email(value):
    email = (value or '').strip().lower()
    if not email:
        return None
    if '@' not in email or '.' not in email.split('@', 1)[-1]:
        return None
    return email

@leads_bp.route('/')
@login_required
def list_leads():
    """Список заявок"""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('dashboard.index'))
    
    return render_template('leads/list.html', title='Заявки')

@leads_bp.route('/<int:lead_id>')
@login_required
def lead_detail(lead_id):
    """Детали заявки"""
    if current_user.role not in ['MANAGER', 'DIRECTOR']:
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('dashboard.index'))
    
    lead = Lead.query.get_or_404(lead_id)
    
    if current_user.role == 'MANAGER' and lead.manager_id != current_user.id:
        flash('Эта заявка не принадлежит вам', 'danger')
        return redirect(url_for('leads.list_leads'))
    
    return render_template('leads/detail.html', lead=lead)

@leads_bp.route('/create', methods=['GET', 'POST'])
@login_required
def create_lead():
    """Создание заявки"""
    if current_user.role != 'MANAGER':
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('dashboard.index'))
    
    if request.method == 'POST':
        student_name = request.form.get('student_name')
        student_phone = request.form.get('student_phone')
        student_email = _clean_email(request.form.get('student_email'))
        parent_name = request.form.get('parent_name')
        parent_phone = request.form.get('parent_phone')
        subject_id = request.form.get('subject_id')
        tutor_id = request.form.get('tutor_id')
        work_type = request.form.get('work_type')
        client_price = request.form.get('client_price')
        tariff = request.form.get('tariff')
        tariff_cost = request.form.get('tariff_cost')
        trial_date = request.form.get('trial_date')
        who_pays = request.form.get('who_pays')
        comment = request.form.get('comment')
        
        # Валидация
        if not student_name or not subject_id or not tutor_id or not work_type or not client_price or not tariff:
            flash('Заполните обязательные поля', 'danger')
            return redirect(url_for('leads.create_lead'))
        
        # Валидация: хотя бы один контакт
        if not student_phone and not parent_phone:
            flash('Необходим хотя бы один контакт (ученик или родитель)', 'danger')
            return redirect(url_for('leads.create_lead'))
        
        tutor = User.query.get(tutor_id)
        if (
            not tutor or tutor.role != 'TUTOR'
            or (current_user.role == 'MANAGER' and tutor.manager_id != current_user.id)
        ):
            flash('Репетитор не найден в вашем штате', 'danger')
            return redirect(url_for('leads.create_lead'))
        
        subject = SubjectCatalog.query.get(subject_id)
        if not subject:
            flash('Предмет не найден', 'danger')
            return redirect(url_for('leads.create_lead'))
        
        rate_info = RateService.describe_rate(tutor.id, work_type, subject.id)
        tutor_rate = rate_info['rate']
        if tutor_rate <= 0:
            flash(rate_info['label'], 'danger')
            return redirect(url_for('leads.create_lead'))
        
        lead = Lead(
            manager_id=current_user.id,
            tutor_id=tutor.id,
            subject_id=subject.id,
            student_name=student_name,
            student_email=student_email,
            student_phone=student_phone,
            parent_name=parent_name,
            parent_phone=parent_phone,
            who_pays=who_pays or 'parent',
            work_type=work_type,
            tariff=tariff,
            tariff_cost=int(tariff_cost) if tariff_cost else None,
            client_price=int(client_price),
            tutor_rate_snapshot=tutor_rate,
            spread=int(client_price) - tutor_rate,
            trial_date=DateTimeUtils.parse_wall(trial_date) if trial_date else None,
            trial_status=LeadStatus.NEW.value,
            outcome=LeadOutcome.PENDING.value,
            comment=comment
        )
        
        db.session.add(lead)
        db.session.commit()
        
        guest_link = GuestService.generate_guest_link(lead.id)
        guest_code = guest_link.split('code=')[1] if 'code=' in guest_link else None
        
        flash(f'Заявка создана! Код для гостя: {guest_code}', 'success')
        
        return redirect(url_for('leads.lead_detail', lead_id=lead.id))
    
    tutors = RateService.tutors_for(current_user)
    subjects = SubjectCatalog.query.filter_by(is_active=True).all()
    
    return render_template('leads/form.html', tutors=tutors, subjects=subjects)

@leads_bp.route('/<int:lead_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_lead(lead_id):
    if current_user.role != 'MANAGER':
        flash('Доступ запрещён', 'danger')
        return redirect(url_for('dashboard.index'))
    
    lead = Lead.query.get_or_404(lead_id)
    
    if lead.manager_id != current_user.id:
        flash('Эта заявка не принадлежит вам', 'danger')
        return redirect(url_for('leads.list_leads'))
    
    if lead.is_fixed:
        flash('Заявка зафиксирована и не редактируется', 'danger')
        return redirect(url_for('leads.lead_detail', lead_id=lead.id))
    
    if request.method == 'POST':
        # Обновляем поля
        lead.student_name = request.form.get('student_name')
        lead.student_email = _clean_email(request.form.get('student_email'))
        lead.student_phone = request.form.get('student_phone')
        lead.parent_name = request.form.get('parent_name')
        lead.parent_phone = request.form.get('parent_phone')
        lead.subject_id = request.form.get('subject_id')
        lead.tutor_id = request.form.get('tutor_id')
        lead.work_type = request.form.get('work_type')
        lead.client_price = request.form.get('client_price')
        lead.tariff = request.form.get('tariff')
        lead.tariff_cost = request.form.get('tariff_cost')
        lead.trial_date = DateTimeUtils.parse_wall(request.form.get('trial_date')) if request.form.get('trial_date') else None
        
        tutor = User.query.get(lead.tutor_id)
        if (
            not tutor or tutor.role != 'TUTOR'
            or tutor.manager_id != current_user.id
        ):
            flash('Репетитор не найден в вашем штате', 'danger')
            return redirect(url_for('leads.edit_lead', lead_id=lead.id))
        subject = SubjectCatalog.query.get(lead.subject_id)
        tutor_rate = RateService.get_rate(lead.tutor_id, lead.work_type, lead.subject_id)
        lead.tutor_rate_snapshot = tutor_rate if tutor_rate > 0 else lead.tutor_rate_snapshot
        lead.spread = lead.client_price - lead.tutor_rate_snapshot
        
        db.session.commit()
        
        flash('Заявка обновлена', 'success')
        return redirect(url_for('leads.lead_detail', lead_id=lead.id))
    
    tutors = RateService.tutors_for(current_user)
    subjects = SubjectCatalog.query.filter_by(is_active=True).all()
    
    return render_template('leads/form.html', lead=lead, tutors=tutors, subjects=subjects)