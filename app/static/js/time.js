// ============================================
// ЧАСЫ В TOPBAR И ПОЯС ПОЛЬЗОВАТЕЛЯ
// Наивная строка из API — это UTC.
// ============================================

function userTimezone() {
    return window.USER_TIMEZONE || getTimezone();
}

window.parseUtc = function (value) {
    if (!value) return null;
    if (value instanceof Date) return isNaN(value.getTime()) ? null : value;
    var text = String(value).trim();
    if (!/[zZ]$/.test(text) && !/[+-]\d{2}:\d{2}$/.test(text)) {
        text = text.replace(' ', 'T');
        if (/^\d{4}-\d{2}-\d{2}$/.test(text)) text += 'T00:00:00';
        text += 'Z';
    }
    var date = new Date(text);
    return isNaN(date.getTime()) ? null : date;
};

window.formatUserDateTime = function (value) {
    var date = window.parseUtc(value);
    if (!date) return '';
    try {
        return new Intl.DateTimeFormat('ru-RU', {
            timeZone: userTimezone(),
            day: '2-digit',
            month: '2-digit',
            year: 'numeric',
            hour: '2-digit',
            minute: '2-digit',
            hour12: false
        }).format(date);
    } catch (e) {
        return date.toLocaleString('ru-RU');
    }
};

window.formatUserClock = function (value) {
    var date = window.parseUtc(value);
    if (!date) return '';
    try {
        return new Intl.DateTimeFormat('ru-RU', {
            timeZone: userTimezone(),
            hour: '2-digit',
            minute: '2-digit',
            hour12: false
        }).format(date);
    } catch (e) {
        return '';
    }
};

window.userDayBoundsIso = function () {
    var tz = userTimezone();
    var day = new Intl.DateTimeFormat('en-CA', {
        timeZone: tz,
        year: 'numeric',
        month: '2-digit',
        day: '2-digit'
    }).format(new Date());
    var parts = day.split('-');
    function wallToUtc(hh, mm, ss) {
        var guess = Date.UTC(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]), hh, mm, ss);
        var fmt = new Intl.DateTimeFormat('en-US', {
            timeZone: tz,
            hour12: false,
            year: 'numeric',
            month: '2-digit',
            day: '2-digit',
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit'
        });
        var map = {};
        fmt.formatToParts(new Date(guess)).forEach(function (part) { map[part.type] = part.value; });
        var hour = map.hour === '24' ? 0 : Number(map.hour);
        var asUtc = Date.UTC(Number(map.year), Number(map.month) - 1, Number(map.day), hour, Number(map.minute), Number(map.second));
        return new Date(guess - (asUtc - guess));
    }
    return {
        start: wallToUtc(0, 0, 0).toISOString(),
        end: wallToUtc(23, 59, 59).toISOString()
    };
};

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