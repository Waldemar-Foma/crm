// ============================================
// ЧАСЫ В TOPBAR
// ============================================

function getTimezone() {
    const el = document.getElementById('currentDateTime');
    if (el && el.dataset.timezone) {
        return el.dataset.timezone;
    }
    return 'Europe/Moscow';
}

function updateClock() {
    const userTimezone = window.USER_TIMEZONE || getTimezone();
    const now = new Date();
    const options = {
        timeZone: userTimezone,
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false
    };

    try {
        const formatted = new Intl.DateTimeFormat('ru-RU', options).format(now);
        const clockText = document.getElementById('clockText');
        if (clockText) clockText.textContent = formatted;
    } catch (e) {
        const fallbackOptions = Object.assign({}, options, { timeZone: 'UTC' });
        const fallback = new Intl.DateTimeFormat('ru-RU', fallbackOptions).format(now);
        const clockText = document.getElementById('clockText');
        if (clockText) clockText.textContent = fallback + ' (UTC)';
    }
}

// Запуск
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () {
        updateClock();
        setInterval(updateClock, 1000);
    });
} else {
    updateClock();
    setInterval(updateClock, 1000);
}