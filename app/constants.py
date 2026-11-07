class PlatformConstants:
    PAYMENT_LINK_TTL_DAYS = 3
    
    AUTO_ARCHIVE_DAYS = 30
    
    PAUSE_LIMIT_DAYS = 60
    FREE_CANCEL_DEADLINE = "23:59"
    
    STUDENT_TEXT_MIN_LENGTH = 10
    
    EMPLOYEE_TEXT_MIN_LENGTH = 30
    TUTOR_LOAD_TARGET = 60
    TUTOR_LOAD_ZONES = {
        'free': 54,
        'optimal': 60,
        'overload': 60
    }
    
    SPREAD_THRESHOLDS = {
        'danger': 1200,
        'weak': 1600,
        'medium': 2200,
        'strong': 2200
    }
    
    RATING_THRESHOLDS = {
        'high': 90,
        'medium': 60,
        'min_trials': 5
    }
    
    FUNNEL_NORM_THRESHOLDS = {
        'responses': 70,
        'read': 40,
        'answered': 50,
        'trial': 90
    }
    
    PAYMENT_RHYTHM = "weekly"
    PAYMENT_DELAY_WEEKS = 1
    
    OWNER_TARGETS = {
        'romi': 250,
        'payback': 3,
        'churn': 8
    }
    
    PAGE_SIZE = 20
    
    CONVERSION_ZONES = {
        'high': 70,
        'medium': 40
    }