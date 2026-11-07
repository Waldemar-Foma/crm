
from app import create_app, db
from app.models import TochkaTransaction, ClientWallet, Lesson
from app.services.tochka_service import TochkaService

app = create_app()
with app.app_context():
    # 1. Найти PENDING-транзакцию (из test_data.py их должно быть несколько)
    txn = TochkaTransaction.query.filter_by(status='PENDING').first()
    print('TXN:', txn.id, txn.payment_id, txn.amount, txn.status)

    # 2. Посмотреть баланс ученика ДО
    wallet_before = ClientWallet.query.filter_by(student_id=txn.student_id).first()
    print('BALANCE BEFORE:', wallet_before.balance)

    # 3. Симулировать оплату
    result = TochkaService.simulate_payment(txn.id)
    print('RESULT:', result)

    # 4. Баланс ПОСЛЕ
    wallet_after = ClientWallet.query.filter_by(student_id=txn.student_id).first()
    print('BALANCE AFTER:', wallet_after.balance)

    # 5. Уроки ученика
    for l in Lesson.query.filter_by(student_id=txn.student_id).all():
        print(f'  Lesson #{l.id} is_paid={l.is_paid} payout={l.payout_status} earned={l.tutor_earned_rub}')
'''

from app import create_app, db
from app.models import User, Student
from app.services.tochka_service import TochkaService
from app.services.balance_service import BalanceService

app = create_app()
with app.app_context():
    # Найдём репетитора и его ученика с долгом
    tutor = User.query.filter_by(role='TUTOR').first()
    print('Tutor:', tutor.id, tutor.full_name)

    # Найдём ученика, у которого есть уроки с этим репетитором
    from app.models import Lesson
    lesson = Lesson.query.filter_by(tutor_id=tutor.id, is_paid=False).first()
    if lesson:
        student_id = lesson.student_id
        print('Student:', student_id)

        # 1. Посмотреть долг
        debt = BalanceService.get_student_debt(student_id, tutor.id)
        print('DEBT:', debt)

        # 2. Создать счёт
        if debt['amount'] > 0:
            result = TochkaService.create_invoice_for_student(
                student_id=student_id,
                tutor_id=tutor.id,
            )
            print('INVOICE:', result)
            db.session.commit()
'''