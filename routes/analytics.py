from flask import Blueprint, render_template
from flask_login import login_required, current_user
from app.services.analytics_service import AnalyticsService

analytics_bp = Blueprint('analytics', __name__)

@analytics_bp.route('/')
@login_required
def dashboard():
    if current_user.role != 'DIRECTOR':
        return redirect(url_for('dashboard.index'))
    
    service = AnalyticsService()
    data = service.get_director_dashboard()
    return render_template('analytics/dashboard.html', data=data)