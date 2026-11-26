from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import Student, StudentSubject
from app.api.decorators import api_protected

students_api_bp = Blueprint('students_api', __name__)

@students_api_bp.route('/', methods=['GET'])
@login_required
def list_students():
    """Список учеников с пагинацией."""
    if current_user.role == 'DIRECTOR':
        query = Student.query
    elif current_user.role == 'MANAGER':
        query = Student.query.filter_by(manager_id=current_user.id)
    elif current_user.role == 'TUTOR':
        query = Student.query.join(StudentSubject).filter(
            StudentSubject.tutor_id == current_user.id
        )
    else:
        return jsonify({'students': [], 'pagination': {}})
    
    query = query.order_by(Student.id)
    
    from app.utils.pagination import Pagination
    pagination = Pagination.from_query(query)
    
    return jsonify(pagination.to_dict(
        items_func=lambda s: {
            'id': s.id,
            'full_name': s.full_name,
            'status': s.status,
            'source': s.source,
            'subjects_count': s.subjects.count()
        }
    ))

@students_api_bp.route('/<int:student_id>')
@login_required
def get_student(student_id):
    return jsonify({'student_id': student_id, 'message': 'Детали ученика'})

@students_api_bp.route('/', methods=['POST'])
@api_protected
def create_student():
    return jsonify({'message': 'Ученик создан'})

@students_api_bp.route('/<int:student_id>/subjects', methods=['POST'])
@api_protected
def add_subject(student_id):
    return jsonify({'message': f'Предмет добавлен ученику {student_id}'})