import sys
import os
import logging
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from telegram import Update
from telegram.ext import Application, CommandHandler, CallbackQueryHandler
from app import create_app
from bot.handlers import start, bind, stop, help_command, status_command, callback_handler, notify_on
from bot.scheduler import start_scheduler

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN')


def run_bot():
    """Запуск бота"""
    if not BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN не установлен!")
        return
    
    app = create_app()
    
    application = Application.builder().token(BOT_TOKEN).build()
    application.bot_data['app'] = app
    
    # Команды
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("bind", bind))
    application.add_handler(CommandHandler("stop", stop))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("status", status_command))
    application.add_handler(CommandHandler("notify_on", notify_on))
    application.add_handler(CallbackQueryHandler(callback_handler))
    
    # Запускаем планировщик в отдельном потоке
    start_scheduler(app)
    
    logger.info("Bot started!")
    application.run_polling()


if __name__ == '__main__':
    run_bot()