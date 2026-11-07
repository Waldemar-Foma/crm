METRIC_DESCRIPTIONS = {
    # Финансовые метрики
    'net_profit': 'Чистая прибыль — итоговый финансовый результат компании после вычета всех расходов и налогов.',
    'revenue': 'Выручка — общая сумма денег, полученная от оплаченных счетов за период.',
    'gross_profit': 'Валовая прибыль = Выручка минус себестоимость (выплаты репетиторам).',
    'operating_profit': 'Операционная прибыль = Валовая прибыль минус операционные расходы.',
    'tax': 'Фиксированный налог, установленный в настройках системы.',
    'avg_spread': 'Спред — разница между ценой для клиента и выплатой репетитору.',
    'net_profit_margin': 'Маржинальность = (Чистая прибыль / Выручка) × 100%.',
    'spread': 'Спред = Цена клиента (за час) минус выплата репетитору (за час).',
    
    # Маркетинговые метрики
    'romi': 'ROMI — эффективность маркетинговых инвестиций. Цель: ≥ 250%.',
    'ltv_cac': 'LTV/CAC — соотношение пожизненной ценности клиента к стоимости привлечения.',
    
    # Метрики учеников
    'total_students': 'Общее количество учеников в системе.',
    'active_students': 'Количество учеников со статусом "Активен".',
    'retention': 'Удержание — процент активных учеников от общего числа.',
    
    # Воронка продаж
    'responses': 'Количество откликов на маркетинговые кампании.',
    'read': 'Количество прочитанных сообщений.',
    'answered': 'Количество полученных ответов.',
    'trial': 'Количество проведённых пробных занятий.',
    'regular': 'Количество учеников, перешедших на регулярные занятия.',
    
    # Дополнительные
    'tutors_count': 'Количество репетиторов в системе.',
    'managers_count': 'Количество менеджеров в системе.',
    'total_leads': 'Общее количество заявок.',
    'tutor_load': 'Загрузка репетиторов (часы за месяц).',
    'funnel': 'Воронка продаж — этапы от отклика до регулярного ученика.',
    'leaderboard': 'Рейтинг менеджеров по конверсии.',
    'audit': 'Журнал аудита — аномалии требующие внимания.',
    'profit_tree': 'Дерево заработка — структура прибыли компании.',
    'key_metrics': 'Ключевые метрики бизнеса.',
    'financial_metrics': 'Финансовые показатели компании.'
}


def get_metric_description(metric):
    """Получить описание метрики по ключу."""
    return METRIC_DESCRIPTIONS.get(metric, 'Описание отсутствует')


def get_metric_icon(metric):
    """Получить иконку для метрики."""
    icons = {
        'net_profit': 'bi-wallet2',
        'revenue': 'bi-coin',
        'gross_profit': 'bi-arrow-up-circle',
        'operating_profit': 'bi-arrow-right-circle',
        'tax': 'bi-receipt',
        'avg_spread': 'bi-currency-exchange',
        'net_profit_margin': 'bi-percent',
        'spread': 'bi-currency-exchange',
        'romi': 'bi-graph-up',
        'ltv_cac': 'bi-coin',
        'total_students': 'bi-people-fill',
        'active_students': 'bi-person-check-fill',
        'retention': 'bi-people',
        'responses': 'bi-chat-fill',
        'read': 'bi-eye-fill',
        'answered': 'bi-check-circle-fill',
        'trial': 'bi-star-fill',
        'regular': 'bi-trophy-fill',
        'tutors_count': 'bi-person-badge-fill',
        'managers_count': 'bi-person-fill',
        'total_leads': 'bi-file-earmark-text-fill',
        'tutor_load': 'bi-bar-chart-fill',
        'funnel': 'bi-funnel-fill',
        'leaderboard': 'bi-trophy-fill',
        'audit': 'bi-shield-exclamation',
        'profit_tree': 'bi-pie-chart-fill',
        'key_metrics': 'bi-graph-up-arrow',
        'financial_metrics': 'bi-calculator-fill'
    }
    return icons.get(metric, 'bi-info-circle')
