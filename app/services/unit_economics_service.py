from app import db
from app.models import Lead, Student, TochkaTransaction
from app.models.enums import LeadTariff, LeadOutcome, TochkaPaymentStatus
from datetime import datetime, date, timedelta


class UnitEconomicsService:

    @staticmethod
    def get_unit_economics(manager_id=None, month=None):
        """Юнит-экономика на основе TochkaTransaction."""
        if month is None:
            month = date.today().replace(day=1)
        elif isinstance(month, str):
            month = datetime.strptime(month, '%Y-%m').date()

        start_date = month
        if month.month == 12:
            end_date = month.replace(year=month.year + 1, month=1)
        else:
            end_date = month.replace(month=month.month + 1)

        start_dt = datetime.combine(start_date, datetime.min.time())
        end_dt = datetime.combine(end_date, datetime.min.time())

        # --- Заявки по тарифам ---
        response_leads_q = Lead.query.filter(
            Lead.created_at >= start_dt,
            Lead.created_at < end_dt,
            Lead.tariff == LeadTariff.RESPONSE.value
        )
        commission_leads_q = Lead.query.filter(
            Lead.created_at >= start_dt,
            Lead.created_at < end_dt,
            Lead.tariff == LeadTariff.COMMISSION.value
        )

        if manager_id:
            response_leads_q = response_leads_q.filter_by(manager_id=manager_id)
            commission_leads_q = commission_leads_q.filter_by(manager_id=manager_id)

        response_leads = response_leads_q.all()
        commission_leads = commission_leads_q.all()

        # --- CAC ---
        total_response_costs = sum(lead.tariff_cost or 0 for lead in response_leads)
        total_commission_costs = sum(
            lead.tariff_cost or 0 for lead in commission_leads
            if lead.outcome == LeadOutcome.AGREED.value
        )

        response_conversions = sum(
            1 for lead in response_leads
            if lead.outcome == LeadOutcome.AGREED.value
        )
        commission_conversions = sum(
            1 for lead in commission_leads
            if lead.outcome == LeadOutcome.AGREED.value
        )

        cac_response = round(total_response_costs / response_conversions) if response_conversions > 0 else 0
        cac_commission = round(total_commission_costs / commission_conversions) if commission_conversions > 0 else 0

        # --- LTV (по TochkaTransaction за 3 месяца) ---
        three_months_ago = start_dt - timedelta(days=90)

        paid_txns_q = TochkaTransaction.query.filter(
            TochkaTransaction.status == TochkaPaymentStatus.PAID.value,
            TochkaTransaction.paid_at >= three_months_ago
        )

        if manager_id:
            student_ids = [
                s.id for s in Student.query.filter_by(manager_id=manager_id).all()
            ]
            paid_txns_q = paid_txns_q.filter(TochkaTransaction.student_id.in_(student_ids))

        paid_txns = paid_txns_q.all()

        total_revenue = sum(float(t.amount or 0) for t in paid_txns)
        unique_students = len(set(t.student_id for t in paid_txns))
        ltv = round(total_revenue / unique_students) if unique_students > 0 else 0

        # --- ROMI ---
        romi_response = (
            round((ltv * response_conversions - total_response_costs) / total_response_costs * 100)
            if total_response_costs > 0 else 0
        )

        # --- LTV/CAC ---
        ltv_cac_response = round(ltv / cac_response, 1) if cac_response > 0 else 0
        ltv_cac_commission = round(ltv / cac_commission, 1) if cac_commission > 0 else 0

        return {
            'cac': {
                'response': cac_response,
                'commission': cac_commission
            },
            'ltv': ltv,
            'ltv_cac': {
                'response': ltv_cac_response,
                'commission': ltv_cac_commission
            },
            'romi': {
                'response': romi_response
            },
            'conversions': {
                'response': response_conversions,
                'commission': commission_conversions
            },
            'costs': {
                'response': total_response_costs,
                'commission': total_commission_costs
            }
        }