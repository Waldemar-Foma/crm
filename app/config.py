import os
from dotenv import load_dotenv
from datetime import timedelta

load_dotenv()

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-secret-key-change-in-production'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or 'sqlite:///crm.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ECHO = False
    
    TOCHKA_SANDBOX = os.environ.get('TOCHKA_SANDBOX', 'false').lower() == 'true'
    TOCHKA_API_URL = os.environ.get('TOCHKA_API_URL', 'https://enter.tochka.com/uapi')
    TOCHKA_JWT_TOKEN = os.environ.get('TOCHKA_JWT_TOKEN', '')
    TOCHKA_MERCHANT_ID = os.environ.get('TOCHKA_MERCHANT_ID', '')
    TOCHKA_CUSTOMER_CODE = os.environ.get('TOCHKA_CUSTOMER_CODE', '')
    TOCHKA_ACCOUNT_ID = os.environ.get('TOCHKA_ACCOUNT_ID', '')
    TOCHKA_WEBHOOK_SECRET = os.environ.get('TOCHKA_WEBHOOK_SECRET', '')
    # JWK Точки (JSON). Пусто — ключ берётся с
    # https://enter.tochka.com/doc/openapi/static/keys/public
    TOCHKA_WEBHOOK_JWK = os.environ.get('TOCHKA_WEBHOOK_JWK', '')
    TOCHKA_SSL_VERIFY = os.environ.get('TOCHKA_SSL_VERIFY', 'true').lower() == 'true'
    # Статичная умная ссылка из кабинета Точки. Сумма, назначение и номер заказа
    # подставляются параметрами. Пусто — ссылку создаёт API эквайринга.
    TOCHKA_SMART_LINK = os.environ.get('TOCHKA_SMART_LINK', '').strip()
    # Реквизиты номинального счёта Консоли. Пустые — перевод с расчётного счёта не создаётся.
    CONSOLE_NOMINAL_BIK = os.environ.get('CONSOLE_NOMINAL_BIK', '')
    CONSOLE_NOMINAL_ACCOUNT = os.environ.get('CONSOLE_NOMINAL_ACCOUNT', '')
    CONSOLE_NOMINAL_NAME = os.environ.get('CONSOLE_NOMINAL_NAME', '')
    CONSOLE_NOMINAL_INN = os.environ.get('CONSOLE_NOMINAL_INN', '')

    SESSION_COOKIE_HTTPONLY = True
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)

    # Конфигурация MAX
    MAX_BOT_TOKEN = os.getenv('MAX_BOT_TOKEN')
    MAX_BOT_USERNAME = os.getenv('MAX_BOT_USERNAME')
    MAX_API_BASE_URL = os.getenv('MAX_API_BASE_URL', 'platform-api2.max.ru')

    CONSOLE_API_TOKEN = os.environ.get('CONSOLE_API_TOKEN', '')
    CONSOLE_API_BASE_TASKS = os.environ.get(
        'CONSOLE_API_BASE_TASKS', 'https://api.konsol.pro/bus/alpha'
    )
    CONSOLE_API_BASE_ACTS = os.environ.get(
        'CONSOLE_API_BASE_ACTS', 'https://api.konsol.pro/v2'
    )
    
    CONSOLE_NOMINAL_ACCOUNT_MIN_BUFFER = int(
        os.environ.get('CONSOLE_NOMINAL_ACCOUNT_MIN_BUFFER', '1000')
    )
    CONSOLE_WEBHOOK_ALLOWED_IPS = [
        ip.strip()
        for ip in os.environ.get(
            'CONSOLE_WEBHOOK_ALLOWED_IPS',
            '84.201.153.160,158.160.48.198,84.201.153.101,158.160.170.215'
        ).split(',')
        if ip.strip()
    ]

    ITEMS_PER_PAGE = 20
    INVOICE_LIFETIME_DAYS = 3
    
    WEBHOOK_SECRET = os.environ.get('WEBHOOK_SECRET') or 'change-me-in-production'
    WEBHOOK_SIGNATURE_HEADER = 'X-Webhook-Signature'  # Заголовок с подписью

class DevelopmentConfig(Config):
    DEBUG = True
    SQLALCHEMY_DATABASE_URI = os.environ.get('DEV_DATABASE_URL') or 'sqlite:///crm_dev.db'

class ProductionConfig(Config):
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or 'postgresql://user:pass@localhost/crm'

config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}

def get_config():
    env = os.environ.get('FLASK_ENV', 'development')
    return config.get(env, config['default'])
