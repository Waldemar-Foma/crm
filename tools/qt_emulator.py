"""
TutorDesk: Панель эмуляции и защиты проекта (PySide6 / Qt6)

Автономный GUI-эмулятор:
- Точка Банк (вебхук оплаты)
- Консоль.Про (машина времени)
- Юридические оферты
- Аудит и откаты
- Уведомления
- Быстрые действия (создание уроков, заявок, учеников)

Запуск:
    python tools/qt_emulator.py
"""

import os
import sys
import random
import logging
from datetime import datetime, timedelta, date
from decimal import Decimal

# === Путь к корню проекта ===
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

# === PySide6 ===
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QTabWidget, QWidget,
    QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QComboBox, QTextEdit, QMessageBox,
    QGroupBox, QFormLayout, QSpinBox, QDoubleSpinBox,
    QCheckBox, QFrame, QSplitter, QListWidget, QListWidgetItem,
    QScrollArea, QGridLayout, QDialog, QDialogButtonBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
    QDateEdit, QTimeEdit, QDateTimeEdit, QSizePolicy
)
from PySide6.QtCore import Qt, QDateTime, QTimer, QDate, QTime, Signal
from PySide6.QtGui import QFont, QColor, QPalette, QTextCursor

# === Flask-приложение ===
from app import create_app, db
from app.models import (
    User, Student, StudentSubject, SubjectCatalog,
    ClientWallet, TutorWallet, Lesson, Lead, RateCard,
    TochkaTransaction, ConsoleWeeklyTask, ConsolePayoutBatch,
    DocumentAcceptanceLog, AuditLog, Notification
)
from app.models.enums import (
    Role, PayoutStatus, TochkaPaymentStatus, TochkaOperationType,
    ConsoleTaskStatus, ConsoleBatchStatus, DocumentType,
    LeadStatus, LeadOutcome, LessonOutcome, StudentStatus
)


# ============================================================
# Flask app
# ============================================================
flask_app = create_app()


# ============================================================
# ЛОГИ
# ============================================================
logger = logging.getLogger('qt_emulator')
logger.setLevel(logging.DEBUG)
if not logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter('%(asctime)s [%(levelname)s] %(message)s'))
    logger.addHandler(handler)


# ============================================================
# ОБЩИЙ СТИЛЬ — СВЕТЛАЯ ТЕМА
# ============================================================
LIGHT_STYLE = """
/* ============ ОСНОВА ============ */
QMainWindow, QWidget {
    background: #F4F4F8;
    color: #1A1A24;
    font-family: 'Segoe UI', 'Golos Text', Arial, sans-serif;
    font-size: 13px;
}

/* ============ ЗАГОЛОВКИ ГРУПП ============ */
QGroupBox {
    background: #FFFFFF;
    border: 1px solid #E4E5E8;
    border-radius: 10px;
    margin-top: 14px;
    padding: 16px 12px 12px 12px;
    font-weight: 700;
    color: #1A1A24;
    font-size: 13px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 14px;
    top: 4px;
    padding: 0 8px;
    background: #FFFFFF;
    color: #6C5CE7;
    font-weight: 700;
}

/* ============ ЛЕЙБЛЫ ============ */
QLabel {
    background: transparent;
    color: #1A1A24;
    font-size: 13px;
}
QLabel#header {
    color: #6C5CE7;
    font-size: 16px;
    font-weight: 700;
    padding: 6px 0;
}
QLabel#subheader {
    color: #7A7D85;
    font-size: 12px;
    padding-bottom: 6px;
}
QLabel#status-ok {
    color: #00B894;
    font-size: 12px;
    font-weight: 600;
}
QLabel#status-err {
    color: #E5484D;
    font-size: 12px;
    font-weight: 600;
}

/* ============ КНОПКИ ============ */
QPushButton {
    background: #FFFFFF;
    border: 1.5px solid #E4E5E8;
    border-radius: 8px;
    padding: 8px 16px;
    font-size: 13px;
    font-weight: 600;
    color: #3A3C44;
    min-height: 20px;
}
QPushButton:hover {
    background: #F8F9FC;
    border-color: #A29BFE;
    color: #6C5CE7;
}
QPushButton:pressed {
    background: #F0EEFF;
    border-color: #6C5CE7;
}
QPushButton:disabled {
    background: #F0F1F3;
    color: #A0A3AB;
    border-color: #E4E5E8;
}

/* Основная фиолетовая кнопка */
QPushButton#primary {
    background: #6C5CE7;
    color: #FFFFFF;
    border: none;
    padding: 10px 20px;
    font-size: 13px;
    font-weight: 700;
    border-radius: 8px;
}
QPushButton#primary:hover {
    background: #5A4BD1;
}
QPushButton#primary:pressed {
    background: #4A3EC4;
}
QPushButton#primary:disabled {
    background: #CDCFD4;
    color: #FFFFFF;
}

/* Красная кнопка */
QPushButton#danger {
    background: #E5484D;
    color: #FFFFFF;
    border: none;
    padding: 10px 20px;
    font-weight: 700;
}
QPushButton#danger:hover {
    background: #D43D42;
}
QPushButton#danger:disabled {
    background: #CDCFD4;
}

/* Зелёная кнопка */
QPushButton#success {
    background: #00B894;
    color: #FFFFFF;
    border: none;
    padding: 10px 20px;
    font-weight: 700;
}
QPushButton#success:hover {
    background: #00A381;
}

/* ============ ИНПУТЫ ============ */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit, QDateTimeEdit {
    background: #FFFFFF;
    border: 1.5px solid #E4E5E8;
    border-radius: 8px;
    padding: 7px 12px;
    font-size: 13px;
    color: #1A1A24;
    min-height: 22px;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus,
QDoubleSpinBox:focus, QDateEdit:focus, QTimeEdit:focus, QDateTimeEdit:focus {
    border-color: #6C5CE7;
    background: #FFFFFF;
}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled,
QDoubleSpinBox:disabled {
    background: #F8F9FC;
    color: #A0A3AB;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox::down-arrow {
    image: none;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid #7A7D85;
    width: 0;
    height: 0;
    margin-right: 8px;
}
QComboBox QAbstractItemView {
    background: #FFFFFF;
    border: 1px solid #E4E5E8;
    border-radius: 8px;
    padding: 4px;
    selection-background-color: #F0EEFF;
    selection-color: #6C5CE7;
    outline: none;
}

/* ============ ТАБЫ ============ */
QTabWidget::pane {
    border: none;
    background: transparent;
    padding: 12px 0;
}
QTabBar {
    background: transparent;
}
QTabBar::tab {
    background: #FFFFFF;
    color: #7A7D85;
    padding: 10px 22px;
    margin-right: 6px;
    border-top-left-radius: 10px;
    border-top-right-radius: 10px;
    border: 1px solid #E4E5E8;
    border-bottom: none;
    font-weight: 600;
    font-size: 13px;
    min-width: 130px;
}
QTabBar::tab:selected {
    background: #FFFFFF;
    color: #6C5CE7;
    border-color: #E4E5E8;
    border-bottom: 3px solid #6C5CE7;
    font-weight: 700;
}
QTabBar::tab:hover:!selected {
    background: #F8F9FC;
    color: #3A3C44;
}

/* ============ ЛОГ-КОНСОЛЬ ============ */
QTextEdit#console {
    background: #FFFFFF;
    border: 1.5px solid #E4E5E8;
    border-radius: 10px;
    padding: 12px;
    font-family: 'JetBrains Mono', 'Consolas', 'Courier New', monospace;
    font-size: 12px;
    color: #1A1A24;
    selection-background-color: #F0EEFF;
    selection-color: #6C5CE7;
}

/* ============ ТАБЛИЦА ============ */
QTableWidget {
    background: #FFFFFF;
    border: 1.5px solid #E4E5E8;
    border-radius: 10px;
    gridline-color: #F0F1F3;
    font-size: 13px;
    color: #1A1A24;
}
QTableWidget::item {
    padding: 6px 10px;
    border-bottom: 1px solid #F0F1F3;
}
QTableWidget::item:selected {
    background: #F0EEFF;
    color: #6C5CE7;
}
QHeaderView::section {
    background: #F8F9FC;
    color: #3A3C44;
    padding: 10px;
    border: none;
    border-bottom: 2px solid #E4E5E8;
    font-weight: 700;
    font-size: 12px;
}

/* ============ СПИСОК ============ */
QListWidget {
    background: #FFFFFF;
    border: 1.5px solid #E4E5E8;
    border-radius: 10px;
    padding: 6px;
    outline: none;
    font-size: 13px;
}
QListWidget::item {
    padding: 8px 12px;
    border-radius: 6px;
    color: #1A1A24;
}
QListWidget::item:selected {
    background: #F0EEFF;
    color: #6C5CE7;
}
QListWidget::item:hover {
    background: #F8F9FC;
}

/* ============ ЧЕКБОКС ============ */
QCheckBox {
    color: #1A1A24;
    font-size: 13px;
    spacing: 8px;
    padding: 4px 0;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border: 2px solid #CDCFD4;
    border-radius: 4px;
    background: #FFFFFF;
}
QCheckBox::indicator:hover {
    border-color: #A29BFE;
}
QCheckBox::indicator:checked {
    background: #6C5CE7;
    border-color: #6C5CE7;
    image: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'><path fill='white' d='M6.5 11.5L3 8l1-1 2.5 2.5L12 4l1 1z'/></svg>");
}

/* ============ СКРОЛЛ ============ */
QScrollBar:vertical {
    background: #F8F9FC;
    width: 10px;
    border-radius: 5px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #CDCFD4;
    border-radius: 5px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover {
    background: #A29BFE;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
    background: none;
}

QScrollBar:horizontal {
    background: #F8F9FC;
    height: 10px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal {
    background: #CDCFD4;
    border-radius: 5px;
    min-width: 30px;
}
QScrollBar::handle:horizontal:hover {
    background: #A29BFE;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
    background: none;
}

/* ============ СТАТУС-БАР ============ */
QStatusBar {
    background: #FFFFFF;
    color: #7A7D85;
    border-top: 1px solid #E4E5E8;
    font-size: 12px;
    padding: 4px 12px;
}

/* ============ SPLITTER ============ */
QSplitter::handle {
    background: #E4E5E8;
    width: 1px;
}
QSplitter::handle:hover {
    background: #A29BFE;
}
"""


# ============================================================
# УТИЛИТЫ UI
# ============================================================
def make_console():
    """Создать консоль с белым фоном и чёрным текстом."""
    console = QTextEdit()
    console.setObjectName('console')
    console.setReadOnly(True)
    return console


def console_append(console: QTextEdit, text: str, color: str = None):
    """Добавить строку в консоль с цветом."""
    ts = datetime.now().strftime('%H:%M:%S')
    prefix = f'<span style="color:#7A7D85;">[{ts}]</span> '
    if color:
        html = f'{prefix}<span style="color:{color};">{text}</span>'
    else:
        html = f'{prefix}<span style="color:#1A1A24;">{text}</span>'
    console.append(html)
    console.moveCursor(QTextCursor.End)


def make_title(text, subtitle=None):
    """Заголовок + подзаголовок."""
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 8)

    title = QLabel(text)
    title.setObjectName('header')
    layout.addWidget(title)

    if subtitle:
        sub = QLabel(subtitle)
        sub.setObjectName('subheader')
        layout.addWidget(sub)

    return box


# ============================================================
# ГЛАВНОЕ ОКНО
# ============================================================
class EmulatorWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('TutorDesk · Панель эмуляции и защиты проекта')
        self.resize(1280, 820)

        # Центральный виджет с табами
        tabs = QTabWidget()
        tabs.setDocumentMode(True)

        tabs.addTab(BankTab(), '🏦 Точка Банк')
        tabs.addTab(ConsoleTab(), '⏰ Консоль.Про')
        tabs.addTab(OfferTab(), '📄 Оферты')
        tabs.addTab(AuditTab(), '🛡️ Аудит и откаты')
        tabs.addTab(NotificationTab(), '🔔 Уведомления')
        tabs.addTab(QuickActionsTab(), '⚡ Быстрые действия')

        self.setCentralWidget(tabs)
        self.statusBar().showMessage(
            f'✅ Flask app инициализирован · endpoints: {len(flask_app.url_map._rules)}'
        )


# ============================================================
# ВКЛАДКА 1: ТОЧКА БАНК
# ============================================================
class BankTab(QWidget):
    def __init__(self):
        super().__init__()

        main = QVBoxLayout(self)
        main.setSpacing(12)

        main.addWidget(make_title(
            '🏦 Эмулятор экваторинга Точка Банк',
            'Симуляция вебхука оплаты: зачисление, погашение уроков, начисление репетитору'
        ))

        # --- Форма ---
        form_group = QGroupBox('Параметры платежа')
        form = QFormLayout(form_group)
        form.setSpacing(10)

        # Ученик
        student_row = QHBoxLayout()
        self.student_combo = QComboBox()
        self.student_combo.setMinimumWidth(400)
        student_row.addWidget(self.student_combo, 1)
        refresh_btn = QPushButton('🔄')
        refresh_btn.setFixedWidth(40)
        refresh_btn.clicked.connect(self.load_students)
        student_row.addWidget(refresh_btn)
        form.addRow('Ученик:', student_row)

        # Сумма
        self.amount_input = QDoubleSpinBox()
        self.amount_input.setRange(500, 1_000_000)
        self.amount_input.setValue(5000)
        self.amount_input.setDecimals(2)
        self.amount_input.setSuffix(' ₽')
        form.addRow('Сумма:', self.amount_input)

        # Тип
        self.op_combo = QComboBox()
        self.op_combo.addItem('Пополнение свободного баланса', TochkaOperationType.REPLENISHMENT.value)
        self.op_combo.addItem('Оплата конкретных уроков', TochkaOperationType.LESSON_PAYMENT.value)
        form.addRow('Тип операции:', self.op_combo)

        main.addWidget(form_group)

        # --- Кнопка ---
        btn = QPushButton('💳 СИМУЛИРОВАТЬ УСПЕШНЫЙ WEBHOOK')
        btn.setObjectName('primary')
        btn.setMinimumHeight(44)
        btn.clicked.connect(self.simulate_webhook)
        main.addWidget(btn)

        # --- Лог ---
        main.addWidget(QLabel('Лог:'))
        self.log = make_console()
        main.addWidget(self.log, 1)

        self.load_students()

    def load_students(self):
        self.student_combo.clear()
        try:
            with flask_app.app_context():
                students = Student.query.order_by(Student.id).limit(100).all()
                for s in students:
                    w = ClientWallet.query.filter_by(student_id=s.id).first()
                    bal = float(w.balance) if w else 0.0
                    self.student_combo.addItem(
                        f'{s.full_name} (ID: {s.id}, баланс: {bal:.2f} ₽, {s.status})',
                        s.id
                    )
                if not students:
                    self.student_combo.addItem('— нет учеников —', None)
        except Exception as e:
            logger.error(f'load_students: {e}')

    def simulate_webhook(self):
        sid = self.student_combo.currentData()
        if not sid:
            QMessageBox.warning(self, 'Внимание', 'Выберите ученика')
            return

        amount = Decimal(str(self.amount_input.value()))
        op_type = self.op_combo.currentData()

        try:
            with flask_app.app_context():
                student = Student.query.get(sid)
                if not student:
                    QMessageBox.critical(self, 'Ошибка', 'Ученик не найден')
                    return

                payment_id = f'tochka_mock_{random.randint(1000, 9999)}'

                console_append(self.log, f'Webhook received: payment_id={payment_id}', '#4A9EE6')
                console_append(self.log, f'  amount={amount} ₽, student={student.full_name} (ID:{sid})')
                console_append(self.log, f'  operation_type={op_type}')

                # Wallet
                wallet = ClientWallet.query.filter_by(student_id=sid).first()
                if not wallet:
                    wallet = ClientWallet(student_id=sid, balance=Decimal('0.00'))
                    db.session.add(wallet)
                    db.session.flush()

                old_balance = wallet.balance or Decimal('0.00')
                wallet.balance = old_balance + amount

                console_append(self.log,
                    f'ClientWallet.balance: {old_balance:.2f} → {wallet.balance:.2f} ₽',
                    '#F5B342')

                # Активация
                if student.status == StudentStatus.NEW.value:
                    student.status = StudentStatus.ACTIVE.value
                    student.activated_at = datetime.utcnow()
                    console_append(self.log, f'Student status: NEW → ACTIVE', '#00B894')

                # Погашение уроков
                unpaid = Lesson.query.filter(
                    Lesson.student_id == sid,
                    Lesson.is_paid == False,
                    Lesson.outcome.in_(['CONDUCTED', 'CHARGED']),
                    Lesson.is_rolled_back == False
                ).order_by(Lesson.scheduled_at.asc()).all()

                console_append(self.log, f'Unpaid lessons found: {len(unpaid)}', '#7C3AED')

                cleared = 0
                for lesson in unpaid:
                    if not lesson.student_subject:
                        continue
                    price = Decimal(str(lesson.student_subject.client_price)) * lesson.duration_hours
                    if wallet.balance < price:
                        break

                    wallet.balance -= price
                    lesson.is_paid = True
                    lesson.paid_at = datetime.utcnow()
                    lesson.payout_status = PayoutStatus.FROZEN.value

                    earned = int(Decimal(str(lesson.student_subject.tutor_rate_snapshot))
                                 * lesson.duration_hours)
                    lesson.tutor_earned_rub = earned

                    tw = TutorWallet.query.filter_by(tutor_id=lesson.tutor_id).first()
                    if not tw:
                        tw = TutorWallet(tutor_id=lesson.tutor_id)
                        db.session.add(tw)
                        db.session.flush()
                    tw.frozen_balance = (tw.frozen_balance or 0) + earned

                    console_append(self.log,
                        f'  Lesson #{lesson.id} cleared · tutor +{earned} ₽ → frozen',
                        '#00B894')
                    cleared += 1

                db.session.commit()

                console_append(self.log,
                    f'✅ OK: {cleared} lessons cleared', '#00B894')
                console_append(self.log,
                    f'   New balance: {wallet.balance:.2f} ₽', '#6C5CE7')

                self.load_students()

        except Exception as e:
            logger.exception('simulate_webhook')
            console_append(self.log, f'❌ Ошибка: {e}', '#E5484D')
            QMessageBox.critical(self, 'Ошибка', str(e))


# ============================================================
# ВКЛАДКА 2: КОНСОЛЬ.ПРО
# ============================================================
class ConsoleTab(QWidget):
    def __init__(self):
        super().__init__()

        main = QVBoxLayout(self)
        main.setSpacing(12)

        main.addWidget(make_title(
            '⏰ Машина времени Консоль.Про',
            'Три шага недельного цикла: бронь → сведение → разморозка'
        ))

        # --- Кнопки-шаги ---
        grid = QGridLayout()
        grid.setSpacing(10)

        btn1 = QPushButton('📅 Шаг 1 · ПОНЕДЕЛЬНИК 06:00\nСоздать брони (1 урок)')
        btn1.setMinimumHeight(70)
        btn1.clicked.connect(self.simulate_monday)
        grid.addWidget(btn1, 0, 0)

        btn2 = QPushButton('📅 Шаг 2 · ВОСКРЕСЕНЬЕ 23:59\nСведение и пачка')
        btn2.setMinimumHeight(70)
        btn2.clicked.connect(self.simulate_sunday)
        grid.addWidget(btn2, 0, 1)

        btn3 = QPushButton('📅 Шаг 3 · ПОНЕДЕЛЬНИК 00:00\nРазморозка балансов')
        btn3.setMinimumHeight(70)
        btn3.clicked.connect(self.simulate_unfreeze)
        grid.addWidget(btn3, 0, 2)

        main.addLayout(grid)

        # --- Кнопка статуса ---
        status_btn = QPushButton('📊 Показать текущее состояние Консоль.Про')
        status_btn.clicked.connect(self.show_status)
        main.addWidget(status_btn)

        # --- Лог ---
        main.addWidget(QLabel('Лог:'))
        self.log = make_console()
        main.addWidget(self.log, 1)

        QTimer.singleShot(300, self.show_status)

    def show_status(self):
        try:
            with flask_app.app_context():
                tasks = ConsoleWeeklyTask.query.order_by(ConsoleWeeklyTask.id.desc()).limit(20).all()
                if not tasks:
                    console_append(self.log, 'Консоль.Про: заданий пока нет', '#F5B342')
                else:
                    console_append(self.log, f'Заданий в БД: {len(tasks)}', '#4A9EE6')
                    for t in tasks[:10]:
                        name = t.tutor.full_name if t.tutor else '—'
                        console_append(self.log,
                            f'  · {name} · week={t.week_start} · '
                            f'status={t.status} · lessons={t.conducted_lessons_count} · '
                            f'payout={t.total_payout_amount} ₽',
                            '#7A7D85')
        except Exception as e:
            logger.error(f'show_status: {e}')

    def simulate_monday(self):
        console_append(self.log, '=== ПОНЕДЕЛЬНИК 06:00 ===', '#6C5CE7')
        try:
            from app.services.console_service import ConsoleService
            with flask_app.app_context():
                created = ConsoleService.create_monday_reservations()
                for task in created:
                    name = task.tutor.full_name if task.tutor else '—'
                    console_append(self.log,
                        f'✅ Бронь: {name} · week={task.week_start}',
                        '#00B894')
                console_append(self.log, f'Создано: {len(created)}', '#6C5CE7')
        except Exception as e:
            logger.exception('simulate_monday')
            console_append(self.log, f'❌ Ошибка: {e}', '#E5484D')

    def simulate_sunday(self):
        console_append(self.log, '=== ВОСКРЕСЕНЬЕ 23:59 ===', '#6C5CE7')
        try:
            from app.services.console_service import ConsoleService
            with flask_app.app_context():
                batch = ConsoleService.reconcile_and_build_batch()
                console_append(self.log,
                    f'✅ Пачка #{batch.id}: total={batch.total_amount} ₽, '
                    f'tutors={batch.tutors_count}', '#00B894')

                tasks = ConsoleWeeklyTask.query.filter_by(batch_id=batch.id).all()
                for t in tasks:
                    name = t.tutor.full_name if t.tutor else '—'
                    console_append(self.log,
                        f'  · {name}: lessons={t.conducted_lessons_count}, '
                        f'payout={t.total_payout_amount} ₽, status={t.status}',
                        '#7A7D85')
        except Exception as e:
            logger.exception('simulate_sunday')
            console_append(self.log, f'❌ Ошибка: {e}', '#E5484D')

    def simulate_unfreeze(self):
        console_append(self.log, '=== ПОНЕДЕЛЬНИК 00:00 ===', '#6C5CE7')
        try:
            from app.services.console_service import ConsoleService
            with flask_app.app_context():
                result = ConsoleService.unfreeze_tutor_balances()
                console_append(self.log,
                    f'✅ Разморожено: {result["total_unfrozen"]} ₽ '
                    f'у {result["tutors_count"]} репетиторов', '#00B894')
        except Exception as e:
            logger.exception('simulate_unfreeze')
            console_append(self.log, f'❌ Ошибка: {e}', '#E5484D')


# ============================================================
# ВКЛАДКА 3: ОФЕРТЫ
# ============================================================
class OfferTab(QWidget):
    def __init__(self):
        super().__init__()

        main = QVBoxLayout(self)
        main.setSpacing(12)

        main.addWidget(make_title(
            '📄 Юридические оферты',
            'Симуляция акцепта публичной оферты и правил ИП'
        ))

        # --- Форма ---
        form_group = QGroupBox('Объект акцепта')
        form = QFormLayout(form_group)
        form.setSpacing(10)

        self.target_type = QComboBox()
        self.target_type.addItem('Lead (гость)', 'lead')
        self.target_type.addItem('Student (клиент)', 'student')
        self.target_type.currentIndexChanged.connect(self.load_targets)
        form.addRow('Тип:', self.target_type)

        self.target_combo = QComboBox()
        self.target_combo.setMinimumWidth(400)
        form.addRow('Объект:', self.target_combo)

        main.addWidget(form_group)

        # --- Кнопка ---
        btn = QPushButton('📄 СИМУЛИРОВАТЬ ПОДПИСЬ ОФЕРТЫ')
        btn.setObjectName('primary')
        btn.setMinimumHeight(44)
        btn.clicked.connect(self.simulate_accept)
        main.addWidget(btn)

        # --- Лог ---
        main.addWidget(QLabel('Лог:'))
        self.log = make_console()
        main.addWidget(self.log, 1)

        self.load_targets()

    def load_targets(self):
        self.target_combo.clear()
        try:
            with flask_app.app_context():
                if self.target_type.currentData() == 'lead':
                    items = Lead.query.order_by(Lead.id.desc()).limit(30).all()
                    for l in items:
                        self.target_combo.addItem(
                            f'#{l.id} · {l.student_name} · {l.trial_status}',
                            l.id
                        )
                else:
                    items = Student.query.order_by(Student.id.desc()).limit(30).all()
                    for s in items:
                        self.target_combo.addItem(
                            f'#{s.id} · {s.full_name} · {s.status}',
                            s.id
                        )
        except Exception as e:
            logger.error(f'load_targets: {e}')

    def simulate_accept(self):
        target_id = self.target_combo.currentData()
        if not target_id:
            QMessageBox.warning(self, 'Внимание', 'Выберите объект')
            return

        target_type = self.target_type.currentData()

        try:
            with flask_app.app_context():
                ip = f'192.168.1.{random.randint(1, 254)}'
                ua = 'Mozilla/5.0 (Qt6-Emulator) TutorDesk/1.0'
                now = datetime.utcnow()

                for doc_type in [DocumentType.OFFER.value, DocumentType.IP_RULES.value]:
                    log = DocumentAcceptanceLog(
                        student_id=target_id if target_type == 'student' else None,
                        lead_id=target_id if target_type == 'lead' else None,
                        guest_identifier=f'emulator_{random.randint(1000, 9999)}',
                        document_type=doc_type,
                        document_version='1.0',
                        client_name=f'Emulator Client {target_id}',
                        ip_address=ip,
                        user_agent=ua,
                        accepted_at=now
                    )
                    db.session.add(log)
                    console_append(self.log,
                        f'📄 {doc_type} для {target_type} #{target_id} · IP: {ip}',
                        '#4A9EE6')

                db.session.commit()
                console_append(self.log, '✅ Записано 2 документа в журнал', '#00B894')

        except Exception as e:
            logger.exception('simulate_accept')
            console_append(self.log, f'❌ Ошибка: {e}', '#E5484D')


# ============================================================
# ВКЛАДКА 4: АУДИТ И ОТКАТЫ
# ============================================================
class AuditTab(QWidget):
    def __init__(self):
        super().__init__()

        main = QVBoxLayout(self)
        main.setSpacing(12)

        main.addWidget(make_title(
            '🛡️ Аудит и откаты действий',
            'Валидация reason >= 30 символов · запись в AuditLog'
        ))

        # --- Форма ---
        form_group = QGroupBox('Откат закрытия урока')
        form = QFormLayout(form_group)
        form.setSpacing(10)

        # Урок
        lesson_row = QHBoxLayout()
        self.lesson_combo = QComboBox()
        self.lesson_combo.setMinimumWidth(500)
        lesson_row.addWidget(self.lesson_combo, 1)
        refresh_btn = QPushButton('🔄')
        refresh_btn.setFixedWidth(40)
        refresh_btn.clicked.connect(self.load_lessons)
        lesson_row.addWidget(refresh_btn)
        form.addRow('Урок:', lesson_row)

        # Причина
        self.reason_input = QLineEdit()
        self.reason_input.setPlaceholderText('Введите причину отката...')
        self.reason_input.textChanged.connect(self.check_reason_length)
        form.addRow('Причина:', self.reason_input)

        # Статус длины
        self.reason_status = QLabel('Символов: 0 / минимум 30')
        self.reason_status.setObjectName('status-err')
        form.addRow('', self.reason_status)

        main.addWidget(form_group)

        # --- Кнопка ---
        self.rollback_btn = QPushButton('🔄 ОТКАТИТЬ ЗАКРЫТИЕ УРОКА')
        self.rollback_btn.setObjectName('danger')
        self.rollback_btn.setMinimumHeight(44)
        self.rollback_btn.setEnabled(False)
        self.rollback_btn.clicked.connect(self.simulate_rollback)
        main.addWidget(self.rollback_btn)

        # --- Логи: 2 колонки ---
        splitter = QSplitter(Qt.Horizontal)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(QLabel('Лог действий:'))
        self.log = make_console()
        left_layout.addWidget(self.log)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(QLabel('Последние записи AuditLog:'))
        self.audit_log = make_console()
        right_layout.addWidget(self.audit_log)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([500, 700])

        main.addWidget(splitter, 1)

        self.load_lessons()
        self.load_audit_log()

    def check_reason_length(self):
        n = len(self.reason_input.text().strip())
        if n >= 30:
            self.reason_status.setText(f'✅ Символов: {n} / 30 — валидно')
            self.reason_status.setObjectName('status-ok')
            self.rollback_btn.setEnabled(True)
        else:
            self.reason_status.setText(f'❌ Символов: {n} / минимум 30')
            self.reason_status.setObjectName('status-err')
            self.rollback_btn.setEnabled(False)

        # Пере-применяем стиль, чтобы цвет обновился
        self.reason_status.style().unpolish(self.reason_status)
        self.reason_status.style().polish(self.reason_status)

    def load_lessons(self):
        self.lesson_combo.clear()
        try:
            with flask_app.app_context():
                lessons = Lesson.query.filter(
                    Lesson.outcome.isnot(None),
                    Lesson.is_rolled_back == False
                ).order_by(Lesson.scheduled_at.desc()).limit(50).all()

                for l in lessons:
                    name = l.student.full_name if l.student else 'Гость'
                    self.lesson_combo.addItem(
                        f'#{l.id} · {name} · {l.outcome} · '
                        f'{l.scheduled_at.strftime("%d.%m.%Y")}',
                        l.id
                    )
                if not lessons:
                    self.lesson_combo.addItem('— нет закрытых уроков —', None)
        except Exception as e:
            logger.error(f'load_lessons: {e}')

    def load_audit_log(self):
        self.audit_log.clear()
        try:
            with flask_app.app_context():
                logs = AuditLog.query.order_by(AuditLog.id.desc()).limit(30).all()
                for log in logs:
                    user_name = log.user.full_name if log.user else '—'
                    console_append(self.audit_log,
                        f'{log.action} · {log.entity_type}#{log.entity_id} · {user_name}',
                        '#F5B342')
                    console_append(self.audit_log,
                        f'   reason: {log.reason[:100]}...',
                        '#7A7D85')
        except Exception as e:
            logger.error(f'load_audit_log: {e}')

    def simulate_rollback(self):
        lesson_id = self.lesson_combo.currentData()
        reason = self.reason_input.text().strip()

        if not lesson_id:
            QMessageBox.warning(self, 'Внимание', 'Выберите урок')
            return

        if len(reason) < 30:
            QMessageBox.warning(self, 'Внимание', 'Причина должна быть не менее 30 символов')
            return

        try:
            with flask_app.app_context():
                director = User.query.filter_by(role=Role.DIRECTOR.value).first()
                if not director:
                    QMessageBox.critical(self, 'Ошибка', 'Директор не найден')
                    return

                from app.services.lesson_service import LessonService
                lesson = LessonService.rollback_lesson(lesson_id, director, reason)

                console_append(self.log, f'✅ Откат урока #{lesson_id}', '#00B894')
                console_append(self.log, f'   reason: {reason}', '#7A7D85')

                self.load_lessons()
                self.load_audit_log()
                self.reason_input.clear()

        except Exception as e:
            logger.exception('simulate_rollback')
            console_append(self.log, f'❌ Ошибка: {e}', '#E5484D')


# ============================================================
# ВКЛАДКА 5: УВЕДОМЛЕНИЯ
# ============================================================
class NotificationTab(QWidget):
    def __init__(self):
        super().__init__()

        main = QVBoxLayout(self)
        main.setSpacing(12)

        main.addWidget(make_title(
            '🔔 Создание уведомлений',
            'Push-уведомления в БД + Telegram + MAX'
        ))

        # --- Форма ---
        form_group = QGroupBox('Параметры уведомления')
        form = QFormLayout(form_group)
        form.setSpacing(10)

        # Получатель
        self.user_combo = QComboBox()
        self.user_combo.setMinimumWidth(400)
        form.addRow('Получатель:', self.user_combo)

        # Заголовок
        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText('Например: «Новое занятие»')
        form.addRow('Заголовок:', self.title_input)

        # Сообщение
        self.message_input = QTextEdit()
        self.message_input.setPlaceholderText('Текст уведомления...')
        self.message_input.setMaximumHeight(100)
        form.addRow('Сообщение:', self.message_input)

        # Тип
        self.type_combo = QComboBox()
        self.type_combo.addItem('ℹ️ Info', 'info')
        self.type_combo.addItem('✅ Success', 'success')
        self.type_combo.addItem('⚠️ Warning', 'warning')
        self.type_combo.addItem('❌ Danger', 'danger')
        self.type_combo.addItem('⭐ Primary', 'primary')
        form.addRow('Тип:', self.type_combo)

        # Ссылка
        self.link_input = QLineEdit()
        self.link_input.setPlaceholderText('/lessons/123 (необязательно)')
        form.addRow('Ссылка:', self.link_input)

        # Флаги
        self.sticky_check = QCheckBox('Липкое (не закрыть без прочтения)')
        form.addRow('', self.sticky_check)

        self.telegram_check = QCheckBox('Отправить в Telegram (если привязан)')
        self.telegram_check.setChecked(True)
        form.addRow('', self.telegram_check)

        self.max_check = QCheckBox('Отправить в MAX (если привязан)')
        self.max_check.setChecked(True)
        form.addRow('', self.max_check)

        main.addWidget(form_group)

        # --- Кнопки ---
        btn_row = QHBoxLayout()

        refresh_btn = QPushButton('🔄 Обновить получателей')
        refresh_btn.clicked.connect(self.load_users)
        btn_row.addWidget(refresh_btn)

        btn_row.addStretch()

        send_btn = QPushButton('🔔 ОТПРАВИТЬ УВЕДОМЛЕНИЕ')
        send_btn.setObjectName('primary')
        send_btn.setMinimumHeight(44)
        send_btn.clicked.connect(self.send_notification)
        btn_row.addWidget(send_btn)

        main.addLayout(btn_row)

        # --- Лог ---
        main.addWidget(QLabel('Лог:'))
        self.log = make_console()
        main.addWidget(self.log, 1)

        self.load_users()

    def load_users(self):
        self.user_combo.clear()
        try:
            with flask_app.app_context():
                users = User.query.filter_by(is_active=True).order_by(User.id).limit(200).all()
                for u in users:
                    tg = '📱' if u.telegram_id else '  '
                    mx = '💬' if u.max_user_id else '  '
                    self.user_combo.addItem(
                        f'{tg}{mx} #{u.id} · {u.full_name} · {u.role} · {u.email}',
                        u.id
                    )
        except Exception as e:
            logger.error(f'load_users: {e}')

    def send_notification(self):
        user_id = self.user_combo.currentData()
        if not user_id:
            QMessageBox.warning(self, 'Внимание', 'Выберите получателя')
            return

        title = self.title_input.text().strip()
        message = self.message_input.toPlainText().strip()

        if not title or not message:
            QMessageBox.warning(self, 'Внимание', 'Заполните заголовок и сообщение')
            return

        try:
            with flask_app.app_context():
                from app.services.notification_service import NotificationService

                # 1. Создаём в БД
                notif = NotificationService.send(
                    user_id=user_id,
                    title=title,
                    message=message,
                    type=self.type_combo.currentData(),
                    is_sticky=self.sticky_check.isChecked(),
                    link=self.link_input.text().strip() or None
                )

                console_append(self.log, f'✅ Notification #{notif.id} создано в БД', '#00B894')
                console_append(self.log, f'   Кому: {notif.user.full_name}', '#7A7D85')
                console_append(self.log, f'   Заголовок: {title}', '#7A7D85')
                console_append(self.log, f'   Тип: {notif.type} · sticky={notif.is_sticky}', '#7A7D85')

                # 2. Внешние каналы (NotificationService сам отправляет)
                u = notif.user
                if self.telegram_check.isChecked() and u.telegram_id:
                    console_append(self.log,
                        f'📱 Telegram: отправлено на {u.telegram_id}', '#4A9EE6')
                elif u.telegram_id:
                    console_append(self.log, f'📱 Telegram: пропущено', '#7A7D85')

                if self.max_check.isChecked() and u.max_user_id:
                    console_append(self.log,
                        f'💬 MAX: отправлено на {u.max_user_id}', '#4A9EE6')
                elif u.max_user_id:
                    console_append(self.log, f'💬 MAX: пропущено', '#7A7D85')

                console_append(self.log, '─' * 50, '#E4E5E8')

                # Очищаем
                self.title_input.clear()
                self.message_input.clear()
                self.link_input.clear()
                self.sticky_check.setChecked(False)

        except Exception as e:
            logger.exception('send_notification')
            console_append(self.log, f'❌ Ошибка: {e}', '#E5484D')
            QMessageBox.critical(self, 'Ошибка', str(e))


# ============================================================
# ВКЛАДКА 6: БЫСТРЫЕ ДЕЙСТВИЯ
# ============================================================
class QuickActionsTab(QWidget):
    def __init__(self):
        super().__init__()

        main = QVBoxLayout(self)
        main.setSpacing(12)

        main.addWidget(make_title(
            '⚡ Быстрые действия',
            'Создание тестовых данных: ученики, уроки, заявки'
        ))

        # --- Группа 1: создание ---
        group1 = QGroupBox('Создать')
        grid1 = QGridLayout(group1)
        grid1.setSpacing(10)

        btn_student = QPushButton('👤 Новый ученик')
        btn_student.clicked.connect(self.create_student)
        grid1.addWidget(btn_student, 0, 0)

        btn_lesson = QPushButton('📅 Новый урок')
        btn_lesson.clicked.connect(self.create_lesson)
        grid1.addWidget(btn_lesson, 0, 1)

        btn_lead = QPushButton('📋 Новая заявка')
        btn_lead.clicked.connect(self.create_lead)
        grid1.addWidget(btn_lead, 0, 2)

        main.addWidget(group1)

        # --- Группа 2: статистика ---
        group2 = QGroupBox('Статистика БД')
        grid2 = QGridLayout(group2)
        grid2.setSpacing(10)

        refresh_btn = QPushButton('📊 Показать статистику')
        refresh_btn.clicked.connect(self.show_stats)
        grid2.addWidget(refresh_btn, 0, 0, 1, 3)

        main.addWidget(group2)

        # --- Группа 3: демо-сценарий ---
        group3 = QGroupBox('Демонстрация')
        layout3 = QVBoxLayout(group3)

        demo_btn = QPushButton('🎬 Запустить полный демо-сценарий (пошагово)')
        demo_btn.setObjectName('primary')
        demo_btn.setMinimumHeight(44)
        demo_btn.clicked.connect(self.run_demo)
        layout3.addWidget(demo_btn)

        main.addWidget(group3)

        # --- Лог ---
        main.addWidget(QLabel('Лог:'))
        self.log = make_console()
        main.addWidget(self.log, 1)

        QTimer.singleShot(200, self.show_stats)

    def show_stats(self):
        try:
            with flask_app.app_context():
                console_append(self.log, '📊 Статистика БД:', '#6C5CE7')

                # Основные
                stats = [
                    ('Users', User.query.count()),
                    ('Students', Student.query.count()),
                    ('Leads', Lead.query.count()),
                    ('Lessons', Lesson.query.count()),
                    ('Subjects', SubjectCatalog.query.count()),
                    ('StudentSubjects', StudentSubject.query.count()),
                    ('RateCards', RateCard.query.count()),
                    ('ClientWallets', ClientWallet.query.count()),
                    ('TutorWallets', TutorWallet.query.count()),
                    ('TochkaTransactions', TochkaTransaction.query.count()),
                    ('ConsoleWeeklyTasks', ConsoleWeeklyTask.query.count()),
                    ('ConsolePayoutBatches', ConsolePayoutBatch.query.count()),
                    ('DocumentAcceptanceLogs', DocumentAcceptanceLog.query.count()),
                    ('AuditLogs', AuditLog.query.count()),
                    ('Notifications', Notification.query.count()),
                ]
                for name, count in stats:
                    color = '#00B894' if count > 0 else '#A0A3AB'
                    console_append(self.log, f'  {name:<26} {count}', color)

                console_append(self.log, '', '#E4E5E8')

        except Exception as e:
            logger.exception('show_stats')
            console_append(self.log, f'❌ Ошибка: {e}', '#E5484D')

    def create_student(self):
        """Быстрое создание тестового ученика."""
        try:
            with flask_app.app_context():
                # Менеджер
                manager = User.query.filter_by(role=Role.MANAGER.value, is_active=True).first()
                if not manager:
                    QMessageBox.critical(self, 'Ошибка', 'Менеджер не найден')
                    return

                # Ученик
                num = random.randint(1000, 9999)
                student = Student(
                    full_name=f'Тестовый Ученик #{num}',
                    email=f'student_{num}@test.local',
                    phone=f'+7 900 {random.randint(100, 999)}-{random.randint(10, 99)}-{random.randint(10, 99)}',
                    messenger='TELEGRAM',
                    messenger_id=f'@test_student_{num}',
                    manager_id=manager.id,
                    status=StudentStatus.NEW.value,
                    source='LEAD'
                )
                student.generate_family_code(ttl_days=14)
                db.session.add(student)
                db.session.flush()

                # Кошелёк
                wallet = ClientWallet(student_id=student.id, balance=Decimal('0.00'))
                db.session.add(wallet)

                db.session.commit()

                console_append(self.log,
                    f'👤 Создан ученик: {student.full_name} (ID:{student.id})',
                    '#00B894')
                console_append(self.log,
                    f'   Семейный код: {student.family_access_code}',
                    '#7A7D85')
                console_append(self.log,
                    f'   Менеджер: {manager.full_name}',
                    '#7A7D85')

                self.show_stats()

        except Exception as e:
            logger.exception('create_student')
            console_append(self.log, f'❌ Ошибка: {e}', '#E5484D')

    def create_lesson(self):
        """Быстрое создание тестового урока."""
        try:
            with flask_app.app_context():
                # Ищем пару студент-предмет
                ss = StudentSubject.query.filter_by(is_active=True).first()
                if not ss:
                    QMessageBox.warning(self, 'Внимание',
                        'Нет активных StudentSubject. Создайте ученика + предмет через API.')
                    return

                scheduled_at = datetime.utcnow() + timedelta(days=random.randint(1, 14), hours=random.randint(8, 20))

                lesson = Lesson(
                    student_id=ss.student_id,
                    student_subject_id=ss.id,
                    tutor_id=ss.tutor_id,
                    scheduled_at=scheduled_at,
                    duration_hours=Decimal('1.0'),
                    is_trial=False,
                    payout_status=PayoutStatus.PENDING.value
                )
                db.session.add(lesson)
                db.session.commit()

                console_append(self.log,
                    f'📅 Создан урок #{lesson.id} для {ss.student.full_name} '
                    f'на {scheduled_at.strftime("%d.%m.%Y %H:%M")}',
                    '#00B894')

                self.show_stats()

        except Exception as e:
            logger.exception('create_lesson')
            console_append(self.log, f'❌ Ошибка: {e}', '#E5484D')

    def create_lead(self):
        """Быстрое создание тестовой заявки."""
        try:
            with flask_app.app_context():
                manager = User.query.filter_by(role=Role.MANAGER.value, is_active=True).first()
                tutor = User.query.filter_by(role=Role.TUTOR.value, is_active=True).first()
                subject = SubjectCatalog.query.filter_by(is_active=True).first()

                if not all([manager, tutor, subject]):
                    QMessageBox.critical(self, 'Ошибка',
                        'Нужны менеджер, репетитор и предмет')
                    return

                num = random.randint(1000, 9999)
                lead = Lead(
                    manager_id=manager.id,
                    tutor_id=tutor.id,
                    subject_id=subject.id,
                    student_name=f'Тестовый Клиент #{num}',
                    student_phone=f'+7 900 {random.randint(100, 999)}-{random.randint(10, 99)}-{random.randint(10, 99)}',
                    who_pays='parent',
                    work_type='EGE',
                    tariff='RESPONSE',
                    client_price=2500,
                    tutor_rate_snapshot=1200,
                    spread=1300,
                    trial_status=LeadStatus.NEW.value,
                    outcome=LeadOutcome.PENDING.value,
                    trial_date=datetime.utcnow() + timedelta(days=random.randint(1, 7))
                )
                db.session.add(lead)
                db.session.commit()

                console_append(self.log,
                    f'📋 Создана заявка #{lead.id}: {lead.student_name}',
                    '#00B894')
                console_append(self.log,
                    f'   Репетитор: {tutor.full_name}, предмет: {subject.full_name}',
                    '#7A7D85')

                self.show_stats()

        except Exception as e:
            logger.exception('create_lead')
            console_append(self.log, f'❌ Ошибка: {e}', '#E5484D')

    def run_demo(self):
        """Полный демонстрационный сценарий."""
        console_append(self.log, '=' * 60, '#6C5CE7')
        console_append(self.log, '🎬 ЗАПУСК ПОЛНОГО ДЕМО-СЦЕНАРИЯ', '#6C5CE7')
        console_append(self.log, '=' * 60, '#6C5CE7')

        steps = [
            ('Шаг 1/5: Создание ученика', self.create_student),
            ('Шаг 2/5: Создание урока', self.create_lesson),
            ('Шаг 3/5: Статистика', self.show_stats),
        ]

        for i, (title, fn) in enumerate(steps, 1):
            console_append(self.log, f'\n▸ {title}', '#6C5CE7')
            try:
                fn()
            except Exception as e:
                console_append(self.log, f'   ❌ {e}', '#E5484D')

        console_append(self.log, '\n✅ Демо-сценарий завершён', '#00B894')
        console_append(self.log, '   Используйте другие вкладки для продолжения', '#7A7D85')


# ============================================================
# ЗАПУСК
# ============================================================
def main():
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setStyleSheet(LIGHT_STYLE)

    # Светлая палитра
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor('#F4F4F8'))
    palette.setColor(QPalette.WindowText, QColor('#1A1A24'))
    palette.setColor(QPalette.Base, QColor('#FFFFFF'))
    palette.setColor(QPalette.AlternateBase, QColor('#F8F9FC'))
    palette.setColor(QPalette.Text, QColor('#1A1A24'))
    palette.setColor(QPalette.Button, QColor('#FFFFFF'))
    palette.setColor(QPalette.ButtonText, QColor('#3A3C44'))
    palette.setColor(QPalette.Highlight, QColor('#6C5CE7'))
    palette.setColor(QPalette.HighlightedText, QColor('#FFFFFF'))
    app.setPalette(palette)

    window = EmulatorWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == '__main__':
    main()