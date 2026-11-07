from flask import request, url_for
from math import ceil


class Pagination:
    """Класс для работы с пагинацией."""
    
    def __init__(self, items, page, per_page, total):
        self.items = items
        self.page = page
        self.per_page = per_page
        self.total = total
        
        self.total_pages = ceil(total / per_page) if total > 0 else 1
        self.has_prev = page > 1
        self.has_next = page < self.total_pages
    
    @classmethod
    def from_query(cls, query, page=None, per_page=None, **kwargs):
        """
        Создаёт пагинацию из SQLAlchemy запроса.
        
        Args:
            query: SQLAlchemy запрос
            page: номер страницы (по умолчанию из request.args)
            per_page: элементов на странице (по умолчанию 20)
            **kwargs: дополнительные фильтры для query
        """
        if per_page is None:
            per_page = request.args.get('per_page', 20, type=int)
            per_page = min(per_page, 100)  # Максимум 100 на странице
        
        if page is None:
            page = request.args.get('page', 1, type=int)
            page = max(1, page)
        
        # Применяем фильтры
        for key, value in kwargs.items():
            if value is not None:
                query = query.filter_by(**{key: value})
        
        # Считаем общее количество
        total = query.count()
        
        # Получаем элементы
        items = query.limit(per_page).offset((page - 1) * per_page).all()
        
        return cls(items, page, per_page, total)
    
    @classmethod
    def from_list(cls, items, page=None, per_page=None):
        """Создаёт пагинацию из списка."""
        if per_page is None:
            per_page = request.args.get('per_page', 20, type=int)
            per_page = min(per_page, 100)
        
        if page is None:
            page = request.args.get('page', 1, type=int)
            page = max(1, page)
        
        total = len(items)
        start = (page - 1) * per_page
        end = start + per_page
        paginated_items = items[start:end]
        
        return cls(paginated_items, page, per_page, total)
    
    def to_dict(self, items_func=None):
        """Преобразует пагинацию в словарь для JSON-ответа."""
        if items_func:
            items = [items_func(item) for item in self.items]
        else:
            items = self.items
        
        return {
            'items': items,
            'pagination': {
                'page': self.page,
                'per_page': self.per_page,
                'total': self.total,
                'total_pages': self.total_pages,
                'has_prev': self.has_prev,
                'has_next': self.has_next,
                'prev_page': self.page - 1 if self.has_prev else None,
                'next_page': self.page + 1 if self.has_next else None,
            }
        }
    
    def to_html(self, endpoint=None, **kwargs):
        """Генерирует HTML для пагинации."""
        if endpoint is None:
            endpoint = request.endpoint
        
        pages = []
        total_pages = self.total_pages
        
        # Всегда показываем первую страницу
        pages.append(1)
        
        # Добавляем страницы вокруг текущей
        start_page = max(2, self.page - 2)
        end_page = min(total_pages - 1, self.page + 2)
        
        if start_page > 2:
            pages.append('...')
        
        for p in range(start_page, end_page + 1):
            pages.append(p)
        
        if end_page < total_pages - 1:
            pages.append('...')
        
        if total_pages > 1:
            pages.append(total_pages)
        
        html = '<div class="pagination">'
        
        # Предыдущая страница
        if self.has_prev:
            prev_url = url_for(endpoint, page=self.page - 1, **kwargs)
            html += f'<a href="{prev_url}" class="page-link prev">&laquo;</a>'
        else:
            html += '<span class="page-link prev disabled">&laquo;</span>'
        
        # Страницы
        for p in pages:
            if p == '...':
                html += '<span class="page-link dots">...</span>'
            elif p == self.page:
                html += f'<span class="page-link active">{p}</span>'
            else:
                url = url_for(endpoint, page=p, **kwargs)
                html += f'<a href="{url}" class="page-link">{p}</a>'
        
        # Следующая страница
        if self.has_next:
            next_url = url_for(endpoint, page=self.page + 1, **kwargs)
            html += f'<a href="{next_url}" class="page-link next">&raquo;</a>'
        else:
            html += '<span class="page-link next disabled">&raquo;</span>'
        
        html += '</div>'
        return html