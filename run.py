import os
import socket
import logging
import threading
import time
from app import create_app, db
from app.models import User
from app.services.notification_service import NotificationService
from app.test_data import create_test_data
from ngrok import forward


def connect_ngrok(): 
    forwarder = forward("localhost:5001", authtoken_from_env=True) 
    print(f"🌐 ngrok туннель: {forwarder.url()}")


# def connect_ngrok():
#     authtoken = os.environ.get("NGROK_AUTHTOKEN") or os.environ.get("NGROK_TOKEN")
    
#     if authtoken:
#         listener = forward("5001", authtoken=authtoken)
#     else:
#         listener = forward("5001", authtoken_from_env=True)
    
#     url = listener.url()
#     print(f"🌐 ngrok туннель: {url}")
#     return url

log_dir = 'logs'
if not os.path.exists(log_dir):
    os.makedirs(log_dir)

logging.basicConfig(
    level=logging.ERROR,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(log_dir, 'error.log'), encoding='utf-8')
    ]
)

app = create_app()

def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except:
        return '127.0.0.1'

def check_database():
    try:
        with app.app_context():
            User.query.first()
            return True
    except Exception as e:
        logging.error(f"Ошибка подключения к БД: {e}")
        return False

def notification_cleanup_thread():
    with app.app_context():
        while True:
            try:
                deleted = NotificationService.cleanup_old_notifications(days=7)
                print(f"🧹 Автоочистка: удалено {deleted} старых уведомлений")
            except Exception as e:
                logging.error(f"Ошибка при очистке уведомлений: {e}")
            time.sleep(86400)

def start_cleanup_thread():
    thread = threading.Thread(target=notification_cleanup_thread, daemon=True)
    thread.start()
    print("🧹 Фоновая очистка уведомлений запущена (каждые 24 часа)")

if __name__ == '__main__':
    if os.environ.get('WERKZEUG_RUN_MAIN') != 'true':
        # 1. Создаём таблицы (если их нет)
        with app.app_context():
            db.create_all()
            print("📦 Таблицы проверены/созданы")

        # 2. Проверяем подключение
        if check_database():
            print("✅ БД — исправна")

            # 3. Заполняем тестовыми данными
            with app.app_context():
                create_test_data()

            # 4. ngrok
            try:
                connect_ngrok()
            except Exception as e:
                print(f"⚠️ Ошибка ngrok: {e}")

            # 5. Локальный IP
            local_ip = get_local_ip()
            print("\n" + "=" * 50)
            print("🚀 Vladislav, сервер запущен!")
            print("=" * 50)
            print(f"🌐 Локальный:  http://localhost:5001")
            print(f"🌐 В сети:     http://{local_ip}:5001")
            print("=" * 50)

            start_cleanup_thread()

            # 6. APScheduler для Консоль.Про
            try:
                from app.tasks.cron_jobs import init_scheduler
                init_scheduler()
                print("⏱  APScheduler: check_assignments (30м), poll_acts (1ч), create_period_tasks (06:00)")
            except Exception as e:
                print(f"⚠️ Ошибка запуска APScheduler: {e}")

            print()
        else:
            print("❌ Ошибка: Проверяй logs/error.log")
            exit(1)

    app.run(debug=True, host='0.0.0.0', port=5001)