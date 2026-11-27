(function () {
    'use strict';

    var root = document.getElementById('calendarModule');
    var boot = window.CAL_MODULE;
    if (!root || !boot) return;

    var DOW = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс'];
    var MON = ['янв', 'фев', 'мар', 'апр', 'мая', 'июн', 'июл', 'авг', 'сен', 'окт', 'ноя', 'дек'];
    var MONF = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря'];
    var MONC = ['Январь', 'Февраль', 'Март', 'Апрель', 'Май', 'Июнь', 'Июль', 'Август', 'Сентябрь', 'Октябрь', 'Ноябрь', 'Декабрь'];
    var PALETTE = ['#F3C6C6', '#F6D7B8', '#F3E7A8', '#CDEAD6', '#D5E4F7', '#E4D4F5', '#3E63DD', '#1A1A24', '#5B4FD6'];
    var OUTCOME = {
        CONDUCTED: 'Проведён',
        CHARGED: 'Списан',
        CUSTOM: 'Свой вариант',
        CANCELLED: 'Отменён'
    };

    var csrf = ((document.querySelector('meta[name="csrf-token"]') || {}).content) || '';

    function parseDate(iso) {
        var p = String(iso || '').split('-');
        return new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]));
    }
    function iso(d) {
        return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
    }
    function pad(n) { return String(n).padStart(2, '0'); }
    function addDays(d, n) {
        var x = new Date(d.getFullYear(), d.getMonth(), d.getDate());
        x.setDate(x.getDate() + n);
        return x;
    }
    function todayIso() { return iso(new Date()); }
    function monday(d) { return addDays(d, -((d.getDay() + 6) % 7)); }
    function weekDays(anchor) {
        var start = monday(parseDate(anchor));
        var days = [];
        for (var i = 0; i < 7; i++) days.push(addDays(start, i));
        return days;
    }
    function monthCells(anchor) {
        var d = parseDate(anchor);
        var first = new Date(d.getFullYear(), d.getMonth(), 1);
        var start = monday(first);
        var cells = [];
        for (var i = 0; i < 42; i++) cells.push(addDays(start, i));
        return cells;
    }
    function hm(mins) {
        mins = ((mins % 1440) + 1440) % 1440;
        return pad(Math.floor(mins / 60)) + ':' + pad(mins % 60);
    }
    function toMins(value) {
        var p = String(value || '0:0').split(':');
        return Number(p[0]) * 60 + Number(p[1] || 0);
    }
    function esc(s) {
        return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
            return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
        });
    }
    function toast(message, type) {
        if (window.showToast) window.showToast(message, type || 'info');
    }
    function loadJson(key, fallback) {
        try {
            var raw = localStorage.getItem(key);
            return raw ? JSON.parse(raw) : fallback;
        } catch (e) {
            return fallback;
        }
    }
    function saveJson(key, value) {
        localStorage.setItem(key, JSON.stringify(value));
    }

    var settings = loadJson('crm.cm.settings', {
        clientCancel: false,
        cancelHours: 12,
        showTz: false,
        step: 15,
        rowHeight: 64,
        taskColor: '#F3E7A8',
        lessonColor: '#5B4FD6'
    });
    if (PALETTE.indexOf(settings.taskColor) < 0) settings.taskColor = '#F3E7A8';
    if (PALETTE.indexOf(settings.lessonColor) < 0) settings.lessonColor = '#5B4FD6';
    if (settings.step !== 10 && settings.step !== 15) settings.step = 15;
    settings.rowHeight = Math.max(40, Math.min(120, Number(settings.rowHeight) || 64));
    settings.cancelHours = Math.max(0, Number(settings.cancelHours) || 0);

    var notes = loadJson('crm.cm.notes', {});
    var meta = loadJson('crm.cm.meta', {});
    var noteOpen = {};

    var state = {
        mode: boot.mode || 'week',
        date: boot.date || todayIso(),
        selected: boot.date || todayIso(),
        tutorId: boot.tutorId ? String(boot.tutorId) : '',
        side: 'mini',
        lessons: boot.lessons || [],
        subjects: boot.subjects || [],
        tutors: boot.tutors || [],
        canCreate: !!boot.canCreate,
        role: boot.role || '',
        timezone: boot.timezone || 'Europe/Moscow',
        preview: null,
        lessonId: null,
        miniMonth: (boot.date || todayIso()).slice(0, 8) + '01',
        formKind: 'student',
        formColor: settings.lessonColor,
        miniEdit: false
    };

    function saveSettings() { saveJson('crm.cm.settings', settings); }
    function lessonMeta(id) { return meta[String(id)] || {}; }
    function colorOf(lesson) {
        var own = lessonMeta(lesson.id).color;
        if (own && PALETTE.indexOf(own) >= 0) return own;
        return settings.lessonColor;
    }
    function snap(mins) {
        var step = settings.step;
        var value = Math.round(mins / step) * step;
        var max = 24 * 60 - step;
        if (value < 0) return 0;
        if (value > max) return max;
        return value;
    }
    function spanMinutes(ev) {
        if (ev.preview) return ev.duration;
        return Math.max(settings.step, Math.round(Number(ev.duration) * 60));
    }
    function samePeriod(a, b) {
        if (state.mode === 'day') return a === b;
        if (state.mode === 'week') return iso(monday(parseDate(a))) === iso(monday(parseDate(b)));
        return a.slice(0, 7) === b.slice(0, 7);
    }
    function query() {
        var p = new URLSearchParams();
        p.set('mode', state.mode);
        p.set('date', state.date);
        p.set('filter', 'all');
        if (state.tutorId) p.set('tutor_id', state.tutorId);
        return p;
    }
    function lessonsOn(day) {
        return state.lessons.filter(function (l) { return l.date === day; });
    }
    function pack(items) {
        var sorted = items.slice().sort(function (a, b) {
            return a.minutes - b.minutes || spanMinutes(b) - spanMinutes(a);
        });
        var cols = [];
        sorted.forEach(function (ev) {
            var end = ev.minutes + spanMinutes(ev);
            var placed = false;
            for (var i = 0; i < cols.length; i++) {
                if (cols[i] <= ev.minutes) {
                    ev.col = i;
                    cols[i] = end;
                    placed = true;
                    break;
                }
            }
            if (!placed) {
                ev.col = cols.length;
                cols.push(end);
            }
        });
        var count = Math.max(1, cols.length);
        sorted.forEach(function (ev) { ev.cols = count; });
        return sorted;
    }
    function label() {
        var d = parseDate(state.date);
        if (state.mode === 'day') {
            return d.getDate() + ' ' + MON[d.getMonth()] + ' ' + d.getFullYear();
        }
        if (state.mode === 'month') return MONC[d.getMonth()] + ' ' + d.getFullYear();
        var days = weekDays(state.date);
        var a = days[0];
        var b = days[6];
        if (a.getMonth() === b.getMonth()) {
            return a.getDate() + ' – ' + b.getDate() + ' ' + MON[b.getMonth()] + ' ' + b.getFullYear();
        }
        return a.getDate() + ' ' + MON[a.getMonth()] + ' – ' + b.getDate() + ' ' + MON[b.getMonth()] + ' ' + b.getFullYear();
    }
    function dayTitle(day, full) {
        var d = parseDate(day);
        if (full) {
            return d.getDate() + ' ' + MONF[d.getMonth()] + ' ' + d.getFullYear() + ', ' + DOW[d.getDay() === 0 ? 6 : d.getDay() - 1];
        }
        var dow = DOW[d.getDay() === 0 ? 6 : d.getDay() - 1];
        return dow + ' ' + d.getDate() + ' ' + MON[d.getMonth()];
    }
    function noteOf(day) { return notes[day] || ''; }

    function mount() {
        root.innerHTML =
            '<header class="cm-toolbar" data-cm-toolbar></header>' +
            '<div class="cm-workspace">' +
                '<div class="cm-grid" data-cm-grid data-onboarding="calendar-grid"></div>' +
                '<aside class="cm-side"><div class="cm-panel" data-cm-panel></div></aside>' +
            '</div>';
        root.style.setProperty('--cm-row', settings.rowHeight + 'px');
        root.addEventListener('click', onClick);
        root.addEventListener('change', onChange);
        root.addEventListener('input', onInput);
        root.addEventListener('submit', onSubmit);
        window.addEventListener('popstate', onPop);
        paint(true);
    }

    function paint(withSide) {
        renderToolbar();
        renderGrid();
        if (withSide) renderSide();
    }

    async function reload(push) {
        var res = await fetch('/lessons/_data?' + query().toString(), {
            credentials: 'same-origin',
            headers: { 'Accept': 'application/json' }
        });
        if (!res.ok) {
            toast('Не удалось обновить расписание', 'danger');
            return;
        }
        var data = await res.json();
        state.lessons = data.lessons || [];
        state.subjects = data.subjects || state.subjects;
        state.tutors = data.tutors || state.tutors;
        state.canCreate = !!data.canCreate;
        state.timezone = data.timezone || state.timezone;
        if (push !== false) {
            history.pushState({ cm: 1 }, '', '/lessons/?' + query().toString());
        }
    }

    async function go(mutator) {
        try {
            mutator();
            state.miniMonth = state.date.slice(0, 8) + '01';
            await reload(true);
            var keepForm = state.side === 'create';
            paint(!keepForm);
            if (keepForm) syncFormTimes();
        } catch (err) {
            toast('Не удалось обновить расписание', 'danger');
        }
    }

    function renderToolbar() {
        var bar = root.querySelector('header.cm-toolbar');
        if (!bar) return;
        var modes = [
            ['month', 'Месяц'],
            ['week', 'Неделя'],
            ['day', 'День']
        ];
        var seg = '<div class="cm-seg" role="tablist">' +
            modes.map(function (m) {
                return '<button type="button" data-cm-mode="' + m[0] + '" class="' + (state.mode === m[0] ? 'is-on' : '') + '">' + m[1] + '</button>';
            }).join('') +
            '</div>';
        var nav = '<div class="cm-nav">' +
            '<button type="button" class="cm-navbtn" data-cm-shift="-1" aria-label="Назад">&lt;</button>' +
            '<span class="cm-label">' + esc(label()) + '</span>' +
            '<button type="button" class="cm-navbtn" data-cm-shift="1" aria-label="Вперёд">&gt;</button>' +
            '<button type="button" class="cm-navbtn" data-cm-today aria-label="Сегодня" title="Сегодня">↺</button>' +
            '</div>';
        var tools =
            '<button type="button" class="cm-icon' + (state.side === 'mini' ? ' is-on' : '') + '" data-cm-side="mini" aria-label="Мини-календарь"><i class="bi bi-calendar3"></i></button>' +
            '<button type="button" class="cm-icon' + (state.side === 'notes' ? ' is-on' : '') + '" data-cm-side="notes" aria-label="Заметки"><i class="bi bi-journal-text"></i></button>' +
            '<button type="button" class="cm-icon' + (state.side === 'settings' ? ' is-on' : '') + '" data-cm-side="settings" aria-label="Настройки"><i class="bi bi-gear"></i></button>' +
            (state.canCreate
                ? '<button type="button" class="cm-add" data-cm-add><span>Добавить</span><span class="cm-add__plus">+</span></button>'
                : '');
        bar.innerHTML = '<div class="cm-toolbar__left">' + seg + nav + '</div><div class="cm-toolbar__right" data-onboarding="add-event-btn">' + tools + '</div>';
    }

    function renderGrid() {
        var host = root.querySelector('[data-cm-grid]');
        if (state.mode === 'month') {
            host.innerHTML = '<div class="cm-gbody cm-gbody--month">' + monthHtml() + '</div>';
            return;
        }
        var days = state.mode === 'day'
            ? [parseDate(state.selected || state.date)]
            : weekDays(state.date);
        var row = settings.rowHeight;
        var dayClass = days.length === 1 ? ' cm-ghead--day' : '';
        var bodyClass = days.length === 1 ? ' cm-gbody--day' : '';
        var heads = days.map(function (d) {
            var id = iso(d);
            var numCls = 'cm-num' +
                (id === todayIso() ? ' is-today' : '') +
                (id === state.selected ? ' is-selected' : '');
            var dow = DOW[d.getDay() === 0 ? 6 : d.getDay() - 1];
            var mark = noteOf(id) ? ' style="color:' + settings.taskColor + '"' : '';
            return '<button type="button" class="cm-dhead" data-cm-pick="' + id + '">' +
                '<span class="' + numCls + '">' + d.getDate() + '</span>' +
                '<span class="cm-dow">' + dow.toLowerCase() + '</span>' +
                (noteOf(id) ? '<i class="bi bi-sticky"' + mark + '></i>' : '') +
                '</button>';
        }).join('');
        var hours = '';
        for (var h = 0; h < 24; h++) {
            hours += '<div class="cm-hour"><span>' + pad(h) + ':00</span><i class="cm-dot"></i></div>';
        }
        var cols = days.map(function (d) {
            return columnHtml(iso(d), row);
        }).join('');
        host.innerHTML =
            '<div class="cm-ghead' + dayClass + '"><div></div>' + heads + '</div>' +
            '<div class="cm-gbody' + bodyClass + '"><div class="cm-gutter">' + hours + '</div>' + cols + '</div>';
    }

    function lessonsWord(n) {
        var n10 = n % 10;
        var n100 = n % 100;
        if (n10 === 1 && n100 !== 11) return n + ' занятие';
        if (n10 >= 2 && n10 <= 4 && (n100 < 12 || n100 > 14)) return n + ' занятия';
        return n + ' занятий';
    }

    function cardBox(top, height, leftPct, widthPct, color) {
        return 'top:' + top + 'px;height:' + height + 'px;left:calc(' + leftPct + '% + 4px);width:calc(' + widthPct + '% - 8px);--ev:' + color + ';';
    }

    function lessonButton(ev, style, height) {
        var dur = spanMinutes(ev);
        var cls = 'cm-ev' + (ev.outcome === 'CANCELLED' ? ' is-cancelled' : '');
        return '<button type="button" class="' + cls + '" style="' + style + '" data-cm-lesson="' + ev.id + '" data-pkm="lesson" data-id="' + ev.id + '" data-lesson-id="' + ev.id + '">' +
            '<span class="cm-ev-time">' + hm(ev.minutes) + ' – ' + hm(ev.minutes + dur) + '</span>' +
            '<span class="cm-ev-title">' + esc(ev.student) + '</span>' +
            (height > 46 ? '<span class="cm-ev-sub">' + esc(ev.subject) + '</span>' : '') +
            '</button>';
    }

    function columnHtml(day, row) {
        var real = lessonsOn(day).map(function (l) {
            return {
                id: l.id,
                minutes: l.minutes,
                duration: l.duration,
                student: l.student,
                subject: l.subject,
                tutor: l.tutor,
                outcome: l.outcome,
                color: colorOf(l)
            };
        });
        var byHour = {};
        real.forEach(function (ev) {
            var hour = Math.floor(ev.minutes / 60);
            if (!byHour[hour]) byHour[hour] = [];
            byHour[hour].push(ev);
        });
        var sideBySide = state.mode === 'day' ? 3 : 1;
        var slots = '';
        for (var s = 0; s < 24; s++) slots += '<div class="cm-slot"></div>';
        var cards = '';
        Object.keys(byHour).forEach(function (hourKey) {
            var hour = Number(hourKey);
            var list = byHour[hour];
            if (list.length <= sideBySide) {
                pack(list).forEach(function (ev) {
                    var dur = spanMinutes(ev);
                    var top = (ev.minutes / 60) * row + 2;
                    var height = Math.max(26, (dur / 60) * row - 6);
                    height = Math.min(height, Math.max(26, 24 * row - top - 2));
                    var width = 100 / ev.cols;
                    cards += lessonButton(ev, cardBox(top, height, ev.col * width, width, ev.color), height);
                });
                return;
            }
            var top = hour * row + 2;
            var height = Math.max(26, row - 6);
            cards += '<button type="button" class="cm-ev cm-ev--pile" style="' + cardBox(top, height, 0, 100, settings.lessonColor) + '" data-cm-pile="' + day + '|' + hour + '" title="' + esc(pad(hour) + ':00 · ' + lessonsWord(list.length)) + '">' +
                '<span class="cm-ev-time">' + pad(hour) + ':00</span>' +
                '<span class="cm-ev-badge">' + list.length + '</span>' +
                '</button>';
        });
        if (state.preview && state.preview.date === day) {
            var durP = state.preview.duration;
            var topP = (state.preview.minutes / 60) * row + 2;
            var heightP = Math.max(26, (durP / 60) * row - 6);
            heightP = Math.min(heightP, Math.max(26, 24 * row - topP - 2));
            cards += '<div class="cm-ev cm-ev--preview" style="' + cardBox(topP, heightP, 0, 100, state.formColor || settings.lessonColor) + '">' +
                '<span class="cm-ev-time">' + hm(state.preview.minutes) + ' – ' + hm(state.preview.minutes + durP) + '</span>' +
                '<span class="cm-ev-title">Новое занятие</span></div>';
        }
        return '<div class="cm-col' + (day === state.selected ? ' is-selected' : '') + '" data-date="' + day + '">' + slots + cards + nowLine(day, row) + '</div>';
    }

    function nowLine(day, row) {
        if (day !== todayIso()) return '';
        var now = new Date();
        var mins = now.getHours() * 60 + now.getMinutes();
        var top = (mins / 60) * row;
        return '<div class="cm-now" style="top:' + top + 'px"><span>' + hm(mins) + '</span></div>';
    }

    function monthHtml() {
        var cells = monthCells(state.date);
        var current = parseDate(state.date).getMonth();
        var head = DOW.map(function (d) { return '<div class="cm-mhead">' + d + '</div>'; }).join('');
        var body = cells.map(function (d) {
            var id = iso(d);
            var count = lessonsOn(id).length;
            var mark = count ? '<span class="cm-mdot">' + count + '</span>' : '';
            return '<button type="button" class="cm-mcell' +
                (d.getMonth() !== current ? ' is-out' : '') +
                (id === state.selected ? ' is-selected' : '') +
                '" data-cm-pick="' + id + '">' +
                '<span class="cm-mnum">' + d.getDate() + '</span>' + mark +
                '</button>';
        }).join('');
        return '<div class="cm-month">' + head + body + '</div>';
    }

    function renderSide() {
        var panel = root.querySelector('aside.cm-side > [data-cm-panel]');
        if (!panel || !panel.closest('aside.cm-side')) return;
        if (state.side === 'create') panel.innerHTML = createHtml();
        else if (state.side === 'notes') panel.innerHTML = notesHtml();
        else if (state.side === 'settings') panel.innerHTML = settingsHtml();
        else if (state.side === 'lesson') panel.innerHTML = lessonHtml();
        else if (state.side === 'pile') panel.innerHTML = pileHtml();
        else panel.innerHTML = miniHtml();
        if (window.enhanceSelects) window.enhanceSelects(panel);
        if (window.PushNotifications) window.PushNotifications.fillSlots();
    }

    function paletteHtml(name, current) {
        return '<div class="cm-palette">' + PALETTE.map(function (hex) {
            return '<button type="button" class="cm-swatch' + (hex === current ? ' is-on' : '') + '" data-cm-color="' + name + '" data-hex="' + hex + '" style="background:' + hex + '" aria-label="' + hex + '"></button>';
        }).join('') + '</div>';
    }

    function sideHead(title, closable) {
        return '<div class="cm-side-title"><span>' + title + '</span>' +
            (closable
                ? '<button type="button" class="cm-icon" data-cm-side="mini" aria-label="К мини-календарю"><i class="bi bi-x-lg"></i></button>'
                : '') +
            '</div>';
    }

    function miniHtml() {
        var cells = monthCells(state.miniMonth);
        var shown = parseDate(state.miniMonth);
        var days = DOW.map(function (d) { return '<div class="cm-dow">' + d + '</div>'; }).join('');
        var buttons = cells.map(function (d) {
            var id = iso(d);
            var cls = (d.getMonth() !== shown.getMonth() ? 'is-out ' : '') +
                (id === todayIso() ? 'is-today ' : '') +
                (id === state.selected ? 'is-selected' : '');
            var dot = noteOf(id) ? ' style="box-shadow:inset 0 -3px 0 ' + settings.taskColor + '"' : '';
            return '<button type="button" class="' + cls + '" data-cm-mini="' + id + '"' + dot + '>' + d.getDate() + '</button>';
        }).join('');
        var text = noteOf(state.selected);
        var editor = state.miniEdit
            ? '<textarea data-cm-note="' + state.selected + '" placeholder="Заметка на день">' + esc(text) + '</textarea>'
            : '<p class="cm-note-text">' + (text ? esc(text) : 'Заметка на день') + '</p>';
        return sideHead('Календарь', false) +
            '<div class="cm-mini-nav">' +
                '<button type="button" class="cm-navbtn" data-cm-mini-shift="-1" aria-label="Предыдущий месяц"><i class="bi bi-chevron-left"></i></button>' +
                '<b>' + MONC[shown.getMonth()] + ' ' + shown.getFullYear() + '</b>' +
                '<button type="button" class="cm-navbtn" data-cm-mini-shift="1" aria-label="Следующий месяц"><i class="bi bi-chevron-right"></i></button>' +
            '</div>' +
            '<div class="cm-mini">' + days + buttons + '</div>' +
            '<div class="cm-daynote">' +
                '<div class="cm-daynote__head"><span>' + esc(dayTitle(state.selected, false)) + '</span>' +
                '<button type="button" class="cm-icon" data-cm-mini-edit aria-label="Редактировать заметку"><i class="bi bi-pencil"></i></button></div>' +
                editor +
            '</div>';
    }

    function createHtml() {
        var p = state.preview || { date: state.selected, minutes: 10 * 60, duration: 60 };
        var end = p.minutes + p.duration;
        var endDate = iso(addDays(parseDate(p.date), Math.floor(end / 1440)));
        var options = state.subjects.map(function (s) {
            return '<option value="' + s.id + '" data-price="' + (s.price || '') + '">' + esc(s.label) + '</option>';
        }).join('');
        return sideHead('Добавить занятие', true) +
            '<form class="cm-form" data-cm-form action="/lessons/create" method="post">' +
                '<section class="cm-block">' +
                    '<span class="cm-kicker">Кто</span>' +
                    '<div class="cm-kind">' +
                        '<button type="button" data-cm-kind="group" class="' + (state.formKind === 'group' ? 'is-on' : '') + '">Группа</button>' +
                        '<button type="button" data-cm-kind="student" class="' + (state.formKind === 'student' ? 'is-on' : '') + '">Ученик</button>' +
                    '</div>' +
                    '<div class="cm-flabel" data-cm-pick-group ' + (state.formKind === 'group' ? '' : 'hidden') + '><span>Группа</span>' +
                        '<select class="cm-input" data-ds-skip="1" disabled><option>Групп пока нет</option></select>' +
                    '</div>' +
                    '<div class="cm-flabel" data-cm-pick-student ' + (state.formKind === 'student' ? '' : 'hidden') + '><span>Ученик и предмет</span>' +
                        '<select class="cm-input" name="student_subject_id">' +
                            '<option value="">Выберите ученика</option>' + options +
                        '</select>' +
                    '</div>' +
                    '<p class="cm-hint" data-cm-group-hint ' + (state.formKind === 'group' ? '' : 'hidden') + '>Группы ещё не заведены. Сохранить можно занятие ученика.</p>' +
                '</section>' +
                '<section class="cm-block">' +
                    '<span class="cm-kicker">Когда</span>' +
                    '<label class="cm-flabel">Начало' +
                        '<span class="cm-pair">' +
                            '<input class="cm-date" type="date" name="date" value="' + p.date + '" required>' +
                            '<input class="cm-clock" type="time" name="time" value="' + hm(p.minutes) + '" step="' + (settings.step * 60) + '" required>' +
                        '</span>' +
                    '</label>' +
                    '<label class="cm-flabel">Конец' +
                        '<span class="cm-pair">' +
                            '<input class="cm-date" type="date" name="end_date" value="' + endDate + '" required>' +
                            '<input class="cm-clock" type="time" name="end_time" value="' + hm(end) + '" step="' + (settings.step * 60) + '" required>' +
                        '</span>' +
                    '</label>' +
                '</section>' +
                '<section class="cm-block">' +
                    '<span class="cm-kicker">Ссылки</span>' +
                    '<label class="cm-flabel">Урок<input class="cm-input" type="url" name="meeting_link" placeholder="https://"></label>' +
                    '<label class="cm-flabel">Доска<input class="cm-input" type="url" name="board_link" placeholder="https://"></label>' +
                '</section>' +
                '<section class="cm-block">' +
                    '<span class="cm-kicker">Условия</span>' +
                    '<div class="cm-check"><span>Пробное занятие</span><button type="button" class="cm-switch" data-cm-flag="is_trial" aria-checked="false"></button></div>' +
                    '<div class="cm-check"><span>Повторять</span><button type="button" class="cm-switch" data-cm-flag="repeat" aria-checked="false"></button></div>' +
                    (boot.role === 'TUTOR'
                        ? '<p class="cm-hint" data-cm-repeat hidden>Повтор закроет этот день недели до конца месяца и уйдёт руководителю. Следующий месяц собирается отдельно, его можно взять из прошлого.</p>'
                        : '<label class="cm-flabel" data-cm-repeat hidden>Повторять до<input class="cm-input" type="date" name="repeat_until"></label>') +
                '</section>' +
                '<details class="cm-details"><summary>Доп. опции</summary>' +
                    '<label class="cm-flabel">Цена, ₽/час<input class="cm-input" type="number" name="price" min="0" step="1" placeholder="Из предмета"></label>' +
                    '<div class="cm-check"><span>Оплачено</span><button type="button" class="cm-switch" data-cm-flag="is_paid" aria-checked="false"></button></div>' +
                    '<label class="cm-flabel">Комментарий<textarea class="cm-input cm-area" name="comment" maxlength="500"></textarea></label>' +
                    '<div class="cm-flabel">Цвет' + paletteHtml('form', state.formColor) + '</div>' +
                '</details>' +
                '<button type="submit" class="cm-submit">Добавить занятие</button>' +
            '</form>';
    }

    function notesHtml() {
        var anchor = state.mode === 'month' ? (state.selected || state.date) : state.date;
        var days = weekDays(state.mode === 'day' ? (state.selected || state.date) : anchor);
        var today = todayIso();
        var rows = days.map(function (d) {
            var id = iso(d);
            var open = noteOpen[id];
            var title = dayTitle(id, true) + (id === today ? ' (сегодня)' : '');
            return '<div class="cm-note-row' + (id === today ? ' is-today' : '') + '">' +
                '<div class="cm-note-main"><span>' + esc(title) + '</span>' +
                (open || noteOf(id) ? '<textarea data-cm-note="' + id + '" placeholder="Заметка">' + esc(noteOf(id)) + '</textarea>' : '') +
                '</div>' +
                '<button type="button" class="cm-note-plus" data-cm-note-add="' + id + '" aria-label="Добавить заметку">+</button>' +
                '</div>';
        }).join('');
        return sideHead('Заметки', true) + '<div class="cm-note-list">' + rows + '</div>';
    }

    function settingsHtml() {
        return sideHead('Настройки', true) +
            '<div class="cm-check"><span>Отмена занятия клиентом</span>' +
                '<button type="button" class="cm-switch" data-cm-toggle="clientCancel" aria-checked="' + (settings.clientCancel ? 'true' : 'false') + '"></button></div>' +
            '<label class="cm-field"><span>За часов до занятия</span>' +
                '<input type="number" data-cm-hours min="0" max="168" step="1" value="' + settings.cancelHours + '"' + (settings.clientCancel ? '' : ' disabled') + '></label>' +
            '<div class="cm-check"><span>Отображать часовой пояс клиента</span>' +
                '<button type="button" class="cm-switch" data-cm-toggle="showTz" aria-checked="' + (settings.showTz ? 'true' : 'false') + '"></button></div>' +
            '<div class="cm-field"><span>Сетка календаря</span>' +
                '<div class="cm-seg">' +
                    '<button type="button" data-cm-step="10" class="' + (settings.step === 10 ? 'is-on' : '') + '">по 10 мин</button>' +
                    '<button type="button" data-cm-step="15" class="' + (settings.step === 15 ? 'is-on' : '') + '">по 15 мин</button>' +
                '</div></div>' +
            '<label class="cm-field"><span>Масштаб <b data-cm-scale-label>' + settings.rowHeight + ' px</b></span>' +
                '<input class="cm-range" data-cm-scale type="range" min="40" max="120" step="4" value="' + settings.rowHeight + '"></label>' +
            '<div class="cm-field"><span>Цвет дела по умолчанию</span>' + paletteHtml('task', settings.taskColor) + '</div>' +
            '<div class="cm-field"><span>Цвет занятий по умолчанию</span>' + paletteHtml('lesson', settings.lessonColor) + '</div>' +
            '<div data-push-slot="calendar"></div>';
    }

    function pileHtml() {
        var list = lessonsOn(state.pileDay).filter(function (l) {
            return Math.floor(l.minutes / 60) === state.pileHour;
        }).sort(function (a, b) { return a.minutes - b.minutes; });
        var rows = list.map(function (l) {
            return '<button type="button" class="cm-pile-row" data-cm-lesson="' + l.id + '">' +
                '<b>' + hm(l.minutes) + '</b>' +
                '<span>' + esc(l.student) + '</span>' +
                '<small>' + esc(l.subject) + ' · ' + esc(l.tutor) + '</small>' +
                '</button>';
        }).join('');
        return sideHead(esc(dayTitle(state.pileDay || state.date, false)), true) +
            '<p class="cm-hint">' + pad(state.pileHour || 0) + ':00 · ' + lessonsWord(list.length) + '. Выберите занятие или репетитора в панели сверху.</p>' +
            rows;
    }

    function lessonHtml() {
        var lesson = state.lessons.filter(function (l) { return l.id === state.lessonId; })[0];
        if (!lesson) return sideHead('Занятие', true) + '<p class="cm-hint">Карточка не найдена в этом периоде.</p>';
        var extra = lessonMeta(lesson.id);
        var dur = Math.round(Number(lesson.duration) * 60);
        var links = '';
        if (lesson.meeting_link) links += '<a class="cm-link" href="' + esc(lesson.meeting_link) + '" target="_blank" rel="noopener">Ссылка на урок</a><br>';
        if (extra.board) links += '<a class="cm-link" href="' + esc(extra.board) + '" target="_blank" rel="noopener">Ссылка на доску</a>';
        var badges = '';
        if (lesson.outcome) badges += '<div class="cm-badge">' + esc(OUTCOME[lesson.outcome] || lesson.outcome) + '</div>';
        if (lesson.is_trial) badges += '<div class="cm-badge">Пробное</div>';
        if (lesson.is_paid || extra.paid) badges += '<div class="cm-badge">Оплачено</div>';
        var policy = '';
        if (state.role === 'STUDENT' || state.role === 'PARENT') {
            policy = '<p class="cm-hint">' + (settings.clientCancel
                ? 'Клиент может отменить занятие не позднее чем за ' + settings.cancelHours + ' ч.'
                : 'Отмена занятия клиентом выключена.') + '</p>';
        }
        var staff = '';
        if (state.canCreate && !lesson.outcome) {
            staff =
                '<details class="cm-details"><summary>Закрыть</summary>' +
                    '<form data-cm-action="/lessons/' + lesson.id + '/close">' +
                        '<label class="cm-field"><span>Исход</span><select name="outcome" data-ds-skip="1" required>' +
                            '<option value="CONDUCTED">Проведён</option><option value="CHARGED">Списан</option>' +
                            '<option value="CUSTOM">Свой вариант</option><option value="CANCELLED">Отменён</option></select></label>' +
                        '<label class="cm-field"><span>Комментарий</span><textarea name="comment"></textarea></label>' +
                        '<button class="btn btn-primary" type="submit" style="width:100%">Закрыть занятие</button></form></details>' +
                '<details class="cm-details"><summary>Перенести</summary>' +
                    '<form data-cm-action="/lessons/' + lesson.id + '/move">' +
                        '<div class="cm-split"><label class="cm-field"><span>Дата</span><input type="date" name="date" value="' + lesson.date + '" required></label>' +
                        '<label class="cm-field"><span>Время</span><input type="time" name="time" value="' + hm(lesson.minutes) + '" required></label></div>' +
                        '<label class="cm-field"><span>Причина</span><textarea name="reason" required></textarea></label>' +
                        '<button class="btn btn-secondary" type="submit" style="width:100%">Перенести</button></form></details>' +
                '<details class="cm-details"><summary>Отменить</summary>' +
                    '<form data-cm-action="/lessons/' + lesson.id + '/cancel">' +
                        '<label class="cm-field"><span>Причина</span><textarea name="reason" required></textarea></label>' +
                        '<button class="btn btn-secondary" type="submit" style="width:100%">Отменить занятие</button></form></details>';
        }
        var price = extra.price || lesson.price;
        return sideHead(esc(lesson.student), true) +
            '<p class="cm-hint" style="margin-top:-8px">' + esc(lesson.subject) + ' · ' + esc(lesson.tutor) + '</p>' +
            badges +
            '<p><b>' + esc(dayTitle(lesson.date, false)) + '</b> · ' + hm(lesson.minutes) + ' – ' + hm(lesson.minutes + dur) + '</p>' +
            (price ? '<p class="cm-hint">Цена ' + esc(price) + ' ₽/час</p>' : '') +
            (lesson.comment ? '<p class="cm-note-text">' + esc(lesson.comment) + '</p>' : '') +
            links + policy + staff;
    }

    function syncFormTimes() {
        var form = root.querySelector('[data-cm-form]');
        if (!form || !state.preview) return;
        var end = state.preview.minutes + state.preview.duration;
        form.date.value = state.preview.date;
        form.time.value = hm(state.preview.minutes);
        form.end_date.value = iso(addDays(parseDate(state.preview.date), Math.floor(end / 1440)));
        form.end_time.value = hm(end);
    }

    function previewFromForm(form) {
        var start = toMins(form.time.value);
        var end = toMins(form.end_time.value);
        var from = parseDate(form.date.value);
        var to = parseDate(form.end_date.value);
        var days = Math.round((to - from) / 86400000);
        var dur = days * 1440 + (end - start);
        if (dur < settings.step) dur = settings.step;
        if (dur > 480) dur = 480;
        state.preview = { date: form.date.value, minutes: start, duration: dur, preview: true };
        state.selected = form.date.value;
    }

    function openCreate(day, minutes) {
        if (!state.canCreate) return;
        state.formColor = settings.lessonColor;
        state.preview = {
            date: day || state.selected || state.date,
            minutes: snap(minutes == null ? 10 * 60 : minutes),
            duration: 60,
            preview: true
        };
        state.selected = state.preview.date;
        state.side = 'create';
        paint(true);
    }

    async function onClick(e) {
        var modeBtn = e.target.closest('[data-cm-mode]');
        if (modeBtn) {
            state.mode = modeBtn.dataset.cmMode;
            state.date = state.selected || state.date;
            await go(function () {});
            return;
        }
        var shift = e.target.closest('[data-cm-shift]');
        if (shift) {
            var dir = Number(shift.dataset.cmShift);
            await go(function () {
                var d = parseDate(state.date);
                if (state.mode === 'day') state.date = iso(addDays(d, dir));
                else if (state.mode === 'week') state.date = iso(addDays(d, dir * 7));
                else state.date = iso(new Date(d.getFullYear(), d.getMonth() + dir, 1));
                state.selected = state.date;
            });
            return;
        }
        if (e.target.closest('[data-cm-today]')) {
            var t = todayIso();
            state.mode = state.mode;
            await go(function () {
                state.date = t;
                state.selected = t;
            });
            return;
        }
        var sideBtn = e.target.closest('[data-cm-side]');
        if (sideBtn && !e.target.closest('[data-cm-lesson]')) {
            state.side = sideBtn.dataset.cmSide;
            if (state.side !== 'create') state.preview = null;
            paint(true);
            return;
        }
        if (e.target.closest('[data-cm-add]')) {
            openCreate(state.selected || state.date, 10 * 60);
            return;
        }
        var pileBtn = e.target.closest('[data-cm-pile]');
        if (pileBtn) {
            var pileParts = pileBtn.dataset.cmPile.split('|');
            state.pileDay = pileParts[0];
            state.pileHour = Number(pileParts[1]);
            state.selected = state.pileDay;
            state.side = 'pile';
            state.preview = null;
            paint(true);
            return;
        }
        var lessonBtn = e.target.closest('[data-cm-lesson]');
        if (lessonBtn) {
            state.lessonId = Number(lessonBtn.dataset.cmLesson);
            state.side = 'lesson';
            state.preview = null;
            paint(true);
            return;
        }
        var pick = e.target.closest('[data-cm-pick]');
        if (pick) {
            var picked = pick.dataset.cmPick;
            state.selected = picked;
            if (!samePeriod(state.date, picked)) {
                await go(function () { state.date = picked; });
            } else {
                if (state.preview && state.side === 'create') {
                    state.preview.date = picked;
                    renderGrid();
                    syncFormTimes();
                } else paint(state.side === 'mini' || state.side === 'notes');
            }
            return;
        }
        var col = e.target.closest('.cm-col');
        if (col && !e.target.closest('.cm-ev') && state.canCreate) {
            var rect = col.getBoundingClientRect();
            var minutes = snap(((e.clientY - rect.top) / settings.rowHeight) * 60);
            var was = state.side;
            state.preview = { date: col.dataset.date, minutes: minutes, duration: 60, preview: true };
            state.selected = col.dataset.date;
            state.side = 'create';
            renderToolbar();
            renderGrid();
            if (was === 'create') syncFormTimes();
            else renderSide();
            return;
        }
        var mini = e.target.closest('[data-cm-mini]');
        if (mini) {
            var day = mini.dataset.cmMini;
            state.selected = day;
            if (!samePeriod(state.date, day)) {
                await go(function () { state.date = day; });
            } else if (state.side === 'mini') {
                renderGrid();
                renderSide();
            } else paint(false);
            return;
        }
        var miniShift = e.target.closest('[data-cm-mini-shift]');
        if (miniShift) {
            var md = parseDate(state.miniMonth);
            state.miniMonth = iso(new Date(md.getFullYear(), md.getMonth() + Number(miniShift.dataset.cmMiniShift), 1));
            renderSide();
            return;
        }
        if (e.target.closest('[data-cm-mini-edit]')) {
            state.miniEdit = !state.miniEdit;
            renderSide();
            var area = root.querySelector('[data-cm-note]');
            if (area) area.focus();
            return;
        }
        var addNote = e.target.closest('[data-cm-note-add]');
        if (addNote) {
            noteOpen[addNote.dataset.cmNoteAdd] = true;
            renderSide();
            var box = root.querySelector('[data-cm-note="' + addNote.dataset.cmNoteAdd + '"]');
            if (box) box.focus();
            return;
        }
        var kind = e.target.closest('[data-cm-kind]');
        if (kind) {
            state.formKind = kind.dataset.cmKind;
            root.querySelectorAll('[data-cm-kind]').forEach(function (b) {
                b.classList.toggle('is-on', b === kind);
            });
            var group = root.querySelector('[data-cm-pick-group]');
            var student = root.querySelector('[data-cm-pick-student]');
            var hint = root.querySelector('[data-cm-group-hint]');
            if (group) group.hidden = state.formKind !== 'group';
            if (student) student.hidden = state.formKind !== 'student';
            if (hint) hint.hidden = state.formKind !== 'group';
            return;
        }
        var flag = e.target.closest('[data-cm-flag]');
        if (flag) {
            var on = flag.getAttribute('aria-checked') !== 'true';
            flag.setAttribute('aria-checked', on ? 'true' : 'false');
            if (flag.dataset.cmFlag === 'repeat') {
                var repeat = root.querySelector('[data-cm-repeat]');
                if (repeat) repeat.hidden = !on;
            }
            return;
        }
        var toggle = e.target.closest('[data-cm-toggle]');
        if (toggle) {
            settings[toggle.dataset.cmToggle] = toggle.getAttribute('aria-checked') !== 'true';
            saveSettings();
            renderToolbar();
            renderSide();
            return;
        }
        var stepBtn = e.target.closest('[data-cm-step]');
        if (stepBtn) {
            settings.step = Number(stepBtn.dataset.cmStep);
            saveSettings();
            renderSide();
            renderGrid();
            return;
        }
        var swatch = e.target.closest('[data-cm-color]');
        if (swatch) {
            if (swatch.dataset.cmColor === 'task') settings.taskColor = swatch.dataset.hex;
            else if (swatch.dataset.cmColor === 'lesson') {
                settings.lessonColor = swatch.dataset.hex;
                if (!state.preview) state.formColor = swatch.dataset.hex;
            } else state.formColor = swatch.dataset.hex;
            saveSettings();
            if (state.side === 'settings') renderSide();
            else root.querySelectorAll('[data-cm-color="form"]').forEach(function (b) {
                b.classList.toggle('is-on', b.dataset.hex === state.formColor);
            });
            renderGrid();
            return;
        }
    }

    function onChange(e) {
        if (e.target.matches('[data-cm-hours]')) {
            settings.cancelHours = Math.max(0, Number(e.target.value) || 0);
            saveSettings();
            return;
        }
        var form = e.target.closest('[data-cm-form]');
        if (form && e.target.name !== 'student_subject_id') {
            previewFromForm(form);
            if (!samePeriod(state.date, form.date.value)) {
                state.date = form.date.value;
                reload(true).then(function () {
                    renderToolbar();
                    renderGrid();
                });
            } else renderGrid();
        }
        if (e.target.name === 'student_subject_id') {
            var opt = e.target.selectedOptions && e.target.selectedOptions[0];
            var price = root.querySelector('[name="price"]');
            if (price && opt && opt.dataset.price && !price.value) price.placeholder = opt.dataset.price + ' ₽ из предмета';
        }
    }

    function onInput(e) {
        if (e.target.matches('[data-cm-scale]')) {
            settings.rowHeight = Number(e.target.value);
            saveSettings();
            root.style.setProperty('--cm-row', settings.rowHeight + 'px');
            var lab = root.querySelector('[data-cm-scale-label]');
            if (lab) lab.textContent = settings.rowHeight + ' px';
            renderGrid();
            return;
        }
        if (e.target.matches('[data-cm-note]')) {
            var key = e.target.dataset.cmNote;
            var value = e.target.value.trim();
            if (value) notes[key] = e.target.value;
            else delete notes[key];
            saveJson('crm.cm.notes', notes);
            renderGrid();
        }
    }

    async function onSubmit(e) {
        var form = e.target;
        if (!form.matches('[data-cm-form], [data-cm-action]')) return;
        e.preventDefault();
        if (form.matches('[data-cm-form]')) {
            if (state.formKind !== 'student') {
                toast('Выберите ученика: группы в расписании ещё не заведены', 'warning');
                return;
            }
            if (!form.student_subject_id.value) {
                toast('Выберите ученика', 'warning');
                return;
            }
            previewFromForm(form);
        }
        var fd = new FormData(form);
        if (form.matches('[data-cm-form]')) {
            var hours = Math.round((state.preview.duration / 60) * 100) / 100;
            fd.set('duration_hours', String(hours));
            fd.set('_mode', state.mode);
            fd.set('_date', state.date);
            fd.set('_filter', 'all');
            if (state.tutorId) fd.set('_tutor_id', state.tutorId);
            ['is_trial', 'repeat', 'is_paid'].forEach(function (name) {
                var btn = form.querySelector('[data-cm-flag="' + name + '"]');
                if (btn && btn.getAttribute('aria-checked') === 'true') fd.set(name, 'on');
                else fd.delete(name);
            });
        }
        if (csrf) fd.set('csrf_token', csrf);
        var action = form.dataset.cmAction || form.action;
        var res = await fetch(action, {
            method: 'POST',
            body: fd,
            credentials: 'same-origin',
            headers: {
                'X-Requested-With': 'XMLHttpRequest',
                'X-CSRFToken': csrf
            }
        });
        var data = {};
        try { data = await res.json(); } catch (err) { data = {}; }
        if (!res.ok || data.ok === false) {
            toast(data.error || 'Не получилось сохранить', 'danger');
            return;
        }
        if (form.matches('[data-cm-form]') && data.ids) {
            data.ids.forEach(function (id) {
                meta[String(id)] = {
                    board: form.board_link.value,
                    price: form.price.value,
                    color: state.formColor,
                    paid: fd.get('is_paid') === 'on'
                };
            });
            saveJson('crm.cm.meta', meta);
            state.preview = null;
            state.side = 'mini';
        }
        toast(data.message || 'Сохранено', 'success');
        await reload(false);
        paint(true);
    }

    function onPop() {
        var p = new URLSearchParams(location.search);
        state.mode = p.get('mode') || 'week';
        state.date = p.get('date') || todayIso();
        state.selected = state.date;
        state.tutorId = p.get('tutor_id') || '';
        state.miniMonth = state.date.slice(0, 8) + '01';
        reload(false).then(function () { paint(true); });
    }

    mount();
})();
