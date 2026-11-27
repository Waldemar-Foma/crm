from app import db
from app.models import Lead, FunnelDaily, User
from app.models.enums import LeadStatus, LeadOutcome
from datetime import datetime, date, timedelta
from collections import defaultdict

class FunnelService:
    
    @staticmethod
    def get_funnel_data(manager_id=None, month=None):
        """Получить данные воронки за месяц"""
        if month is None:
            month = date.today().replace(day=1)
        elif isinstance(month, str):
            month = datetime.strptime(month, '%Y-%m').date()
        
        # Начало и конец месяца
        start_date = month
        if month.month == 12:
            end_date = month.replace(year=month.year + 1, month=1)
        else:
            end_date = month.replace(month=month.month + 1)
        
        # Получаем заявки за месяц
        query = Lead.query.filter(
            Lead.created_at >= start_date,
            Lead.created_at < end_date
        )
        
        if manager_id:
            query = query.filter_by(manager_id=manager_id)
        
        leads = query.all()
        
        # Получаем данные по дням
        daily_query = FunnelDaily.query.filter(
            FunnelDaily.date >= start_date,
            FunnelDaily.date < end_date
        )
        
        if manager_id:
            daily_query = daily_query.filter_by(manager_id=manager_id)
        
        daily_data = daily_query.all()
        
        # Формируем данные по дням
        days_data = []
        for day in range(1, (end_date - start_date).days + 1):
            current_date = start_date + timedelta(days=day - 1)
            
            # Ищем данные за этот день
            daily = next((d for d in daily_data if d.date == current_date), None)
            
            # Подсчитываем заявки за этот день
            day_leads = [l for l in leads if l.created_at and l.created_at.date() == current_date]
            
            trial_count = sum(1 for l in day_leads if l.trial_status == LeadStatus.TRIAL_CONDUCTED.value)
            regular_count = sum(1 for l in day_leads if l.outcome == LeadOutcome.AGREED.value)
            
            days_data.append({
                'date': current_date,
                'week_num': (current_date - start_date).days // 7 + 1,
                'responses': daily.responses if daily else 0,
                'read': daily.read if daily else 0,
                'answered': daily.answered if daily else 0,
                'trial': trial_count,
                'regular': regular_count,
                'costs': daily.costs if daily else 0
            })
        
        # Итоги
        total = {
            'responses': sum(d['responses'] for d in days_data),
            'read': sum(d['read'] for d in days_data),
            'answered': sum(d['answered'] for d in days_data),
            'trial': sum(d['trial'] for d in days_data),
            'regular': sum(d['regular'] for d in days_data),
            'costs': sum(d['costs'] for d in days_data)
        }
        
        # Конверсии
        conversions = {}
        if total['responses'] > 0:
            conversions = {
                'read_rate': round(total['read'] / total['responses'] * 100, 1),
                'answered_rate': round(total['answered'] / total['responses'] * 100, 1),
                'trial_rate': round(total['trial'] / total['responses'] * 100, 1),
                'regular_rate': round(total['regular'] / total['responses'] * 100, 1)
            }
        
        return {
            'days': days_data,
            'total': total,
            'conversions': conversions,
            'month': month
        }
    
    @staticmethod
    def get_manager_funnel(manager_id, month=None):
        """Получить воронку конкретного менеджера"""
        return FunnelService.get_funnel_data(manager_id=manager_id, month=month)
    
    @staticmethod
    def get_all_managers_funnel(month=None):
        """Получить общую воронку всех менеджеров"""
        return FunnelService.get_funnel_data(manager_id=None, month=month)