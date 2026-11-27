from flask import Flask, redirect, url_for, render_template, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_required
from flask_migrate import Migrate
import os
from datetime import datetime, timedelta
from app.config import get_config

db = SQLAlchemy()
login_manager = LoginManager()
migrate = Migrate()

def create_app():
    app = Flask(__name__)
    
    config = get_config()
    app.config.from_object(config)
    
    db.init_app(app)
    login_manager.init_app(app)
    
    login_manager.login_view = 'auth.login'
    login_manager.login_message = None
    
    from app.api.auth import auth_api_bp
    from app.api.leads import leads_api_bp
    from app.api.students import students_api_bp
    from app.api.lessons import lessons_api_bp
    from app.api.webhooks import webhooks_bp
    from app.api.notifications import notifications_api_bp
    from app.api.profile import profile_api_bp
    from app.api.calendar import calendar_api_bp
    from app.api import pkm_api_bp
    from app.api.wallet import wallet_api_bp
    from app.api.telegram import telegram_api_bp
    from app.api.support import support_api_bp
    from app.api.guest import guest_api_bp
    from app.api.tutors import tutors_api_bp
    from app.api.max_api import max_api_bp
    from app.routes.max_webhook import max_webhook_bp
    from app.api.homework import homework_api_bp
    from app.api.push import push_api_bp

    app.register_blueprint(homework_api_bp, url_prefix='/api/homework')
    app.register_blueprint(push_api_bp, url_prefix='/api/push')
    app.register_blueprint(tutors_api_bp, url_prefix='/api/tutors')
    app.register_blueprint(wallet_api_bp, url_prefix='/api/wallet')
    app.register_blueprint(pkm_api_bp, url_prefix='/api/pkm')
    app.register_blueprint(calendar_api_bp, url_prefix='/api/calendar')
    app.register_blueprint(profile_api_bp, url_prefix='/api/profile')
    app.register_blueprint(auth_api_bp, url_prefix='/api/auth')
    app.register_blueprint(leads_api_bp, url_prefix='/api/leads')
    app.register_blueprint(students_api_bp, url_prefix='/api/students')
    app.register_blueprint(lessons_api_bp, url_prefix='/api/lessons')
    app.register_blueprint(webhooks_bp, url_prefix='/api/webhooks')
    app.register_blueprint(notifications_api_bp, url_prefix='/api/notifications')
    app.register_blueprint(telegram_api_bp, url_prefix='/api/telegram')
    app.register_blueprint(support_api_bp, url_prefix='/api/support')
    app.register_blueprint(guest_api_bp, url_prefix='/api/guest')
    app.register_blueprint(max_api_bp, url_prefix='/api/max')
    app.register_blueprint(max_webhook_bp)
    
    from app.routes.auth import auth_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.leads import leads_bp
    from app.routes.students import students_bp
    from app.routes.lessons import lessons_bp
    from app.routes.tutors import tutors_bp
    from app.routes.analytics import analytics_bp
    from app.routes.tasks import tasks_bp
    from app.routes.wallet import wallet_bp
    from app.routes.profile import profile_bp
    from app.routes.guest import guest_bp
    from app.routes.hr import hr_bp
    from app.routes.console_desk import console_bp
    from app.routes.funnel import funnel_bp
    
    app.register_blueprint(hr_bp, url_prefix='/hr')
    app.register_blueprint(guest_bp, url_prefix='/guest')
    app.register_blueprint(profile_bp, url_prefix='/profile')
    app.register_blueprint(analytics_bp, url_prefix='/analytics')
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(dashboard_bp, url_prefix='/dashboard')
    app.register_blueprint(leads_bp, url_prefix='/leads')
    app.register_blueprint(students_bp, url_prefix='/students')
    app.register_blueprint(lessons_bp, url_prefix='/lessons')
    app.register_blueprint(tutors_bp, url_prefix='/tutors')
    app.register_blueprint(wallet_bp, url_prefix='/wallet')
    app.register_blueprint(tasks_bp, url_prefix='/tasks')
    app.register_blueprint(console_bp, url_prefix='/console')
    app.register_blueprint(funnel_bp, url_prefix='/funnel')
    

    from app.utils.datetime_utils import DateTimeUtils

    @app.template_filter('datetime_iso')
    def datetime_iso_filter(value):
        return DateTimeUtils.format_iso(value)

    @app.template_filter('datetime_relative')
    def datetime_relative_filter(value):
        return DateTimeUtils.format_relative(value)

    @app.template_filter('work_label')
    def work_label_filter(value):
        labels = {
            'ANY': 'Любой',
            'EGE': 'ЕГЭ',
            'OGE': 'ОГЭ',
            'PROGRESS': 'Повышение успеваемости',
            'CONTROL': 'Контрольная',
            'VPR': 'МЦКО/ВПР',
            'ENTRY': 'Поступление',
        }
        return labels.get(value, value or '—')

    @app.context_processor
    def inject_datetime_utils():
        from app.utils.datetime_utils import DateTimeUtils
        return {
            'now': DateTimeUtils.now(),
            'datetime_utils': DateTimeUtils
        }
    
    public_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'public'))

    @app.route('/manifest.json')
    def pwa_manifest():
        return send_from_directory(public_dir, 'manifest.json', mimetype='application/manifest+json')

    @app.route('/sw.js')
    def service_worker():
        response = send_from_directory(public_dir, 'sw.js', mimetype='application/javascript')
        response.headers['Service-Worker-Allowed'] = '/'
        response.headers['Cache-Control'] = 'no-cache'
        return response

    @app.route('/icons/<path:name>')
    def pwa_icon(name):
        return send_from_directory(os.path.join(public_dir, 'icons'), name)

    @app.route('/')
    def index():
        return redirect(url_for('dashboard.index'))
        

    @app.route('/about')
    def about():
        return render_template('about.html', title='О TutorDesk')

    @app.route('/instruction')
    @login_required
    def instruction():
        return render_template('instruction.html')

    @app.errorhandler(404)
    def page_not_found(e):
        return render_template('errors/404.html'), 404

    @app.errorhandler(500)
    def internal_server_error(e):
        return render_template('errors/500.html'), 500

    @app.context_processor
    def inject_csrf():
        from app.utils.csrf import csrf_token, csrf_input
        return {
            'csrf_token': csrf_token,
            'csrf_input': csrf_input
        }
    
    @app.template_filter('format_number')
    def format_number(value):
        if value is None:
            return '0'
        return f"{int(value):,}".replace(',', ' ')
    
    @app.template_filter('rub')
    def format_rub(value):
        if value is None:
            return '0 ₽'
        return f"{int(value):,}".replace(',', ' ') + ' ₽'
    
    @app.template_filter('money')
    def format_money(value):
        if value is None:
            return '—'
        try:
            value = float(value)
        except (TypeError, ValueError):
            return '—'
        formatted = f"{value:,.0f}".replace(',', ' ')
        return f"{formatted} ₽"
    
    @app.template_filter('money_sign')
    def format_money_with_sign(value):
        if value is None:
            return '—'
        try:
            value = float(value)
        except (TypeError, ValueError):
            return '—'
        if value < 0:
            sign = '−'
            abs_value = abs(value)
        else:
            sign = ''
            abs_value = value
        formatted = f"{abs_value:,.0f}".replace(',', ' ')
        return f"{sign}{formatted} ₽"
    
    @app.template_filter('hours')
    def format_hours(value):
        if value is None:
            return '—'
        try:
            value = float(value)
        except (TypeError, ValueError):
            return '—'
        formatted = f"{value:.1f}".replace('.', ',')
        return f"{formatted} ч"
    
    @app.template_filter('percent')
    def format_percent(value):
        if value is None:
            return '—'
        try:
            value = float(value)
        except (TypeError, ValueError):
            return '—'
        formatted = f"{value:.1f}".replace('.', ',')
        return f"{formatted}%"

    @app.template_filter('role_ru')
    def role_ru(role):
        return {
            'DIRECTOR': 'Руководитель',
            'MANAGER': 'Менеджер',
            'TUTOR': 'Репетитор',
            'STUDENT': 'Ученик',
            'GUEST': 'Гость',
            'HR': 'HR-менеджер',
            'PARENT': 'Родитель'
        }.get(role, role)
    
    def _viewer_clock(value):
        """Наивный datetime в базе — UTC. На экране он в поясе зрителя. date не сдвигаем."""
        if not isinstance(value, datetime):
            return value
        from app.utils.datetime_utils import DateTimeUtils
        shown = DateTimeUtils.to_user_timezone(value, DateTimeUtils.viewer_timezone())
        if shown is None:
            return value
        return shown.replace(tzinfo=None)

    @app.template_filter('format_date')
    def format_date(value, format='%d.%m.%Y'):
        if value is None:
            return ''
        value = _viewer_clock(value)
        return value.strftime(format)
    
    @app.template_filter('format_datetime')
    def format_datetime(value):
        if value is None:
            return ''
        value = _viewer_clock(value)
        return value.strftime('%d.%m.%Y %H:%M')

    @app.template_filter('local_input')
    def local_input(value):
        """Значение для input datetime-local в поясе зрителя."""
        if value is None:
            return ''
        value = _viewer_clock(value)
        return value.strftime('%Y-%m-%dT%H:%M')

    @app.template_filter('local_date')
    def local_date(value):
        """Календарная дата в поясе зрителя, формат поля date."""
        if value is None:
            return ''
        value = _viewer_clock(value)
        return value.strftime('%Y-%m-%d')
    
    @app.template_filter('date_short')
    def date_short(value):
        if value is None:
            return '—'
        if isinstance(value, str):
            try:
                value = datetime.strptime(value, '%Y-%m-%d')
            except:
                return value
        value = _viewer_clock(value)
        return value.strftime('%d.%m.%y')
    
    @app.template_filter('datetime_short')
    def datetime_short(value):
        if value is None:
            return '—'
        if isinstance(value, str):
            try:
                value = datetime.strptime(value, '%Y-%m-%d %H:%M:%S')
            except:
                try:
                    value = datetime.strptime(value, '%Y-%m-%dT%H:%M:%S')
                except:
                    return value
        value = _viewer_clock(value)
        return value.strftime('%d.%m.%y %H:%M')
    
    @app.template_filter('date_long')
    def date_long(value):
        if value is None:
            return '—'
        if isinstance(value, str):
            try:
                value = datetime.strptime(value, '%Y-%m-%d')
            except:
                return value
        value = _viewer_clock(value)
        
        months = [
            'января', 'февраля', 'марта', 'апреля', 'мая', 'июня',
            'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря'
        ]
        
        return f"{value.day} {months[value.month-1]} {value.year}"
    
    @app.context_processor
    def utility_processor():
        from app.models.enums import Role, StudentStatus, LessonOutcome
        return {
            'Role': Role,
            'StudentStatus': StudentStatus,
            'LessonOutcome': LessonOutcome,
            'now': datetime.utcnow(),
            'timedelta': timedelta
        }
    
    @app.template_filter('csrf_input')
    def csrf_input_filter():
        from app.utils.csrf import csrf_input
        return csrf_input()
    
    @app.context_processor
    def inject_csrf():
        from app.utils.csrf import csrf_token, csrf_input
        return {
            'csrf_token': csrf_token,
            'csrf_input': csrf_input
        }
    

    with app.app_context():
        try:
            from app.services.dds_schema import ensure_dds_schema
            ensure_dds_schema()
        except Exception:
            app.logger.exception('Не удалось обновить схему базы')
        try:
            from app.services.push_service import ensure_table
            ensure_table()
        except Exception:
            pass

    return app

@login_manager.user_loader
def load_user(user_id):
    from app.models import User
    return User.query.get(int(user_id))