"""
Точка входа для настройки MAX-бота.

В отличие от Telegram-бота (bot/bot.py), который сам себя "запускает" через
long polling (application.run_polling()), бот в MAX работает через Webhook:
сам приём сообщений уже реализован в app/routes/max_webhook.py и
зарегистрирован прямо в основном Flask-приложении (см. app/__init__.py).

Этот скрипт нужно запустить один раз (при первом деплое или при смене
адреса вебхука), чтобы сообщить платформе MAX, куда слать обновления —
это аналог того, что application.run_polling() делает "неявно" в Telegram.

Использование:
    MAX_BOT_TOKEN=... MAX_WEBHOOK_URL=https://your-domain.com/webhook/max \
    MAX_WEBHOOK_SECRET=your_secret \
        python -m bot.max_bot
"""

import os
import sys
import logging
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.max_service import subscribe_webhook, get_me, MAX_BOT_TOKEN

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)


def setup_max_bot():
    if not MAX_BOT_TOKEN:
        logger.error("MAX_BOT_TOKEN не установлен!")
        return

    webhook_url = os.environ.get('MAX_WEBHOOK_URL')
    if not webhook_url:
        logger.error(
            "MAX_WEBHOOK_URL не установлен! Укажите публичный HTTPS-адрес вида "
            "https://your-domain.com/webhook/max (см. маршрут max_webhook_bp)."
        )
        return

    secret = os.environ.get('MAX_WEBHOOK_SECRET')

    info = get_me()
    if info:
        logger.info(f"Бот MAX: {info.get('name')} (@{info.get('username')})")
    else:
        logger.warning("Не удалось получить информацию о боте — проверьте MAX_BOT_TOKEN")

    result = subscribe_webhook(webhook_url, secret=secret)
    if result.get('success', True):
        logger.info(f"Webhook подписан: {webhook_url}")
    else:
        logger.error(f"Не удалось подписать webhook: {result}")


if __name__ == '__main__':
    print("Настройка MAX-бота (подписка на Webhook)...")
    setup_max_bot()
