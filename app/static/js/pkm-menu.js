(function () {
    'use strict';

    console.log('🟣 pkm-menu.js: старт');

    // ============================================
    // CSRF
    // ============================================
    function getCsrfToken() {
        var meta = document.querySelector('meta[name="csrf-token"]');
        return meta ? meta.getAttribute('content') : '';
    }

    // ============================================
    // МЕНЮ
    // ============================================
    var menu = document.getElementById('pkmMenu');
    if (!menu) {
        menu = document.createElement('div');
        menu.id = 'pkmMenu';
        menu.className = 'context-menu';
        document.body.appendChild(menu);
        console.log('🟣 pkm-menu.js: меню создано');
    } else {
        console.log('🟣 pkm-menu.js: меню найдено');
    }

    // Меню всегда должно быть в body (иначе родитель с transform ломает fixed)
    function ensureMenuInBody() {
        if (menu.parentElement !== document.body) {
            document.body.appendChild(menu);
            console.log('🟣 меню перемещено в body');
        }
    }

    // ============================================
    // TOAST
    // ============================================
    function showToast(message, type) {
        type = type || 'success';
        var old = document.querySelector('.pkm-toast');
        if (old) old.remove();

        var toast = document.createElement('div');
        toast.className = 'pkm-toast';
        var icon = 'bi-check-circle-fill';
        var iconClass = 'success';
        if (type === 'warning') { icon = 'bi-exclamation-triangle-fill'; iconClass = 'warning'; }
        else if (type === 'error') { icon = 'bi-x-circle-fill'; iconClass = 'error'; }
        else if (type === 'info') { icon = 'bi-info-circle-fill'; iconClass = 'info'; }

        toast.innerHTML = '<i class="bi ' + icon + ' ' + iconClass + '"></i> ' + message;
        document.body.appendChild(toast);

        setTimeout(function () {
            toast.style.opacity = '0';
            toast.style.transition = 'opacity 0.3s ease';
            setTimeout(function () { toast.remove(); }, 300);
        }, 3000);
    }

    // ============================================
    // ДАННЫЕ ЭЛЕМЕНТА
    // ============================================
    function getElementData(el) {
        return {
            pkmType: el.dataset.pkm || '',
            metric: el.dataset.metric || '',
            value: el.dataset.value || '',
            formula: el.dataset.formula || '',
            link: el.dataset.link || '',
            name: el.dataset.name || '',
            id: el.dataset.id || el.dataset.lessonId || '',
            title: el.dataset.title || '',
            date: el.dataset.date || el.dataset.day || '',
            day: el.dataset.day || '',
            month: el.dataset.month || '',
            year: el.dataset.year || '',
            hour: el.dataset.hour || '',
            studentId: el.dataset.studentId || '',
            tutorId: el.dataset.tutorId || '',
            leadId: el.dataset.leadId || '',
            taskId: el.dataset.taskId || ''
        };
    }

    // ============================================
    // ОТПРАВКА ДЕЙСТВИЙ
    // ============================================
    function sendAction(action, data, opts) {
        opts = opts || {};
        var url = '/api/pkm/' + action;
        console.log('🟣 sendAction:', action, data);

        fetch(url, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCsrfToken()
            },
            credentials: 'same-origin',
            body: JSON.stringify(data)
        })
            .then(function (res) {
                return res.json().catch(function () { return {}; }).then(function (result) {
                    return { ok: res.ok, result: result };
                });
            })
            .then(function (payload) {
                var result = payload.result || {};
                console.log('🟣 ответ:', result);
                if (!payload.ok || result.error || result.success === false) {
                    if (opts.button) opts.button.disabled = false;
                    showToast(result.error || 'Операция не выполнена', 'error');
                    return;
                }
                if (result.html) {
                    showModalWithContent(result.html, result.title, result.action, result.lesson_id);
                    return;
                }
                if (result.text) { copyToClipboard(result.text); if (result.message) showToast(result.message, 'success'); return; }
                if (result.export_data) {
                    var json = JSON.stringify(result.export_data, null, 2);
                    var blob = new Blob([json], { type: 'application/json' });
                    var urlBlob = URL.createObjectURL(blob);
                    var a = document.createElement('a');
                    a.href = urlBlob;
                    a.download = result.filename || 'data.json';
                    a.click();
                    URL.revokeObjectURL(urlBlob);
                    if (result.message) showToast(result.message, 'success');
                    return;
                }
                if (result.success) {
                    if (opts.modal) opts.modal.remove();
                    if (result.message) showToast(result.message, 'success');
                    if (window.Calendar && typeof window.Calendar.refresh === 'function') {
                        window.Calendar.refresh();
                    } else if (result.reload || result.refresh) {
                        setTimeout(function () { location.reload(); }, 600);
                    }
                    return;
                }
            })
            .catch(function (err) {
                console.error('🟣 ошибка:', err);
                if (opts.button) opts.button.disabled = false;
                showToast('Ошибка: ' + err.message, 'error');
            });
    }

    // ============================================
    // БУФЕР
    // ============================================
    function copyToClipboard(text) {
        if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(text).catch(function () { fallbackCopy(text); });
        } else {
            fallbackCopy(text);
        }
    }
    function fallbackCopy(text) {
        var el = document.createElement('textarea');
        el.value = text;
        el.style.cssText = 'position:fixed;left:-9999px;top:-9999px;';
        document.body.appendChild(el);
        el.select();
        document.execCommand('copy');
        document.body.removeChild(el);
    }

    // ============================================
    // МОДАЛКА (динамическая, для pkm actions)
    // ============================================
    function showModalWithContent(html, title, action, id) {
        var old = document.querySelector('.pkm-dynamic-modal');
        if (old) old.remove();

        var iconMap = {
            'edit_lesson': 'pencil',
            'move_lesson': 'arrow-right',
            'cancel_lesson': 'x-circle',
            'close_lesson': 'check-circle',
            'add_lesson': 'plus-circle',
            'metric_details': 'info-circle'
        };
        var icon = iconMap[action] || 'info-circle';

        var overlay = document.createElement('div');
        overlay.className = 'pkm-dynamic-modal pkm-modal-overlay active';
        overlay.dataset.action = action || '';
        overlay.dataset.id = id || '';

        overlay.innerHTML = '' +
            '<div class="pkm-modal-content" onclick="event.stopPropagation();">' +
                '<div class="pkm-modal-header">' +
                    '<div>' +
                        '<h3><i class="bi bi-' + icon + '-fill"></i> ' + title + '</h3>' +
                        '<div class="sub">Заполните форму</div>' +
                    '</div>' +
                    '<button class="pkm-modal-close" onclick="this.closest(\'.pkm-dynamic-modal\').remove();">✕</button>' +
                '</div>' +
                '<div class="pkm-modal-body">' + html + '</div>' +
                '<div class="pkm-modal-footer">' +
                    '<button class="btn btn-secondary" onclick="this.closest(\'.pkm-dynamic-modal\').remove();">' +
                        '<i class="bi bi-x-circle"></i> Отмена' +
                    '</button>' +
                    '<button class="btn btn-primary" onclick="window.PkmMenu.submitPkmForm(this)">' +
                        '<i class="bi bi-check-circle"></i> Сохранить' +
                    '</button>' +
                '</div>' +
            '</div>';

        document.body.appendChild(overlay);
        if (!overlay.querySelector('form')) {
            var saveBtn = overlay.querySelector('.pkm-modal-footer .btn-primary');
            if (saveBtn) saveBtn.remove();
        }
        initPkmModal(overlay);

        overlay.addEventListener('click', function (e) {
            if (e.target === this) this.remove();
        });

        var closeHandler = function (e) {
            if (e.key === 'Escape') {
                var m = document.querySelector('.pkm-dynamic-modal');
                if (m) m.remove();
                document.removeEventListener('keydown', closeHandler);
            }
        };
        document.addEventListener('keydown', closeHandler);
    }

    function applyCloseComment(root) {
        var outcome = root.querySelector('[name="outcome"]');
        var comment = root.querySelector('[name="comment"]');
        var help = root.querySelector('[data-close-help]');
        if (!outcome || !comment) return;
        var strict = outcome.value === 'CUSTOM' || outcome.value === 'CANCELLED';
        comment.required = strict;
        if (strict) comment.setAttribute('minlength', '10');
        else comment.removeAttribute('minlength');
        if (help) {
            help.textContent = strict
                ? 'Комментарий обязателен, минимум 10 символов'
                : 'Необязательно';
        }
    }

    function initPkmModal(root) {
        applyCloseComment(root);
    }

    function submitPkmForm(btn) {
        var modal = btn.closest('.pkm-dynamic-modal');
        if (!modal) { showToast('Модалка не найдена', 'error'); return; }

        var form = modal.querySelector('form');
        if (!form) { showToast('Форма не найдена', 'error'); return; }

        if (typeof form.checkValidity === 'function' && !form.checkValidity()) {
            if (typeof form.reportValidity === 'function') form.reportValidity();
            return;
        }

        var action = modal.dataset.action;
        var id = modal.dataset.id;

        if (!action) { showToast('Действие не определено', 'error'); return; }

        var formData = new FormData(form);
        var data = {};

        formData.forEach(function (value, key) {
            if (key) data[key] = value;
        });

        form.querySelectorAll('input[type="checkbox"]').forEach(function (cb) {
            if (cb.name) data[cb.name] = cb.checked;
        });

        if (id && !data.lesson_id) data.lesson_id = id;
        data._submit = true;

        btn.disabled = true;
        sendAction(action, data, { modal: modal, button: btn });
    }

    // ============================================
    // НАБОРЫ ПУНКТОВ
    // ============================================
    function getLessonMenu(data) {
        var lessonId = data.id || '';
        var studentId = data.studentId || '';
        return [
            { icon: 'bi bi-pencil', label: 'Редактировать занятие', action: function () {
                if (lessonId) sendAction('edit_lesson', { lesson_id: lessonId });
                else showToast('ID занятия не найден', 'error');
            }},
            { icon: 'bi bi-arrow-right', label: 'Перенести занятие', action: function () {
                if (lessonId) sendAction('move_lesson', { lesson_id: lessonId });
                else showToast('ID занятия не найден', 'error');
            }},
            { icon: 'bi bi-x-circle', label: 'Отменить занятие', danger: true, action: function () {
                if (lessonId) sendAction('cancel_lesson', { lesson_id: lessonId });
                else showToast('ID занятия не найден', 'error');
            }},
            { icon: 'bi bi-check-circle', label: 'Закрыть занятие', action: function () {
                if (lessonId) sendAction('close_lesson', { lesson_id: lessonId });
                else showToast('ID занятия не найден', 'error');
            }},
            { divider: true },
            { icon: 'bi bi-person', label: 'Перейти к ученику', disabled: !studentId, action: function () {
                if (studentId) window.location.href = '/students/' + studentId;
            }}
        ];
    }

    function getMetricMenu(data) {
        var name = data.metric || 'Метрика';
        var value = data.value || '—';
        var items = [];

        if (data.metric) {
            items.push({ icon: 'bi bi-info-circle-fill', label: 'Подробнее о метрике', action: function () {
                sendAction('metric_details', { metric: data.metric, value: data.value });
            }});
        }
        if (value && value !== '—' && value !== '' && value !== 'undefined' && value !== 'null') {
            items.push({ icon: 'bi bi-clipboard', label: 'Копировать значение', action: function () {
                sendAction('copy_metric', { metric: data.metric, value: data.value, name: name });
            }});
        }
        if (items.length > 0) items.push({ divider: true });
        items.push({ icon: 'bi bi-download', label: 'Экспортировать данные (JSON)', action: function () {
            sendAction('export_metric', { metric: data.metric, value: data.value, name: name });
        }});
        return items;
    }

    function getLeadMenu(data) {
        var leadId = data.id || data.leadId || '';
        return [
            { icon: 'bi bi-eye', label: 'Перейти к заявке', action: function () {
                if (leadId) window.location.href = '/leads/' + leadId;
            }},
            { icon: 'bi bi-lock', label: 'Зафиксировать заявку', action: function () {
                if (leadId) sendAction('fix_lead', { lead_id: leadId });
                else showToast('ID заявки не найден', 'error');
            }},
            { divider: true },
            { icon: 'bi bi-person-plus', label: 'Конвертировать в ученика', action: function () {
                if (leadId) sendAction('convert_lead', { lead_id: leadId });
                else showToast('ID заявки не найден', 'error');
            }}
        ];
    }

    // ═══════════════════════════════════════════════════════════
    // STUDENT MENU — здесь теперь вызов новой модалки InvoiceModal
    // ═══════════════════════════════════════════════════════════
    function getStudentMenu(data) {
        var studentId = data.id || data.studentId || '';
        var studentName = data.name || '';

        return [
            { icon: 'bi bi-eye', label: 'Перейти к ученику', action: function () {
                if (studentId) window.location.href = '/students/' + studentId;
            }},
            { icon: 'bi bi-calendar-plus', label: 'Создать занятие', action: function () {
                if (studentId) sendAction('add_lesson', { student_id: studentId });
                else showToast('ID ученика не найден', 'error');
            }},
            { divider: true },
            {
                icon: 'bi bi-file-earmark-text',
                label: 'Создать счёт на оплату',
                action: function () {
                    if (!studentId) {
                        showToast('ID ученика не найден', 'error');
                        return;
                    }
                    if (window.InvoiceModal && typeof window.InvoiceModal.open === 'function') {
                        window.InvoiceModal.open(studentId, studentName);
                    } else {
                        showToast('Модалка счёта не загружена', 'error');
                    }
                }
            }
        ];
    }

    function padHour(hour) {
        if (hour === '' || hour === null || hour === undefined) return '';
        var n = parseInt(hour, 10);
        if (isNaN(n) || n < 0 || n > 23) return '';
        return (n < 10 ? '0' : '') + n + ':00';
    }

    function openAddLesson(data) {
        sendAction('add_lesson', {
            student_id: data.studentId || '',
            date: data.date || data.day || '',
            time: padHour(data.hour)
        });
    }

    function getCalendarDayMenu(data) {
        var date = data.date || data.day || '';
        var time = padHour(data.hour);
        var items = [];

        items.push({
            icon: 'bi bi-plus-circle',
            label: time ? ('Создать занятие на ' + time) : 'Создать занятие',
            action: function () { openAddLesson(data); }
        });

        if (date) {
            items.push({ divider: true });
            items.push({
                icon: 'bi bi-calendar-event',
                label: 'Открыть этот день',
                action: function () {
                    window.location.href = '/lessons/?mode=day&date=' + encodeURIComponent(date);
                }
            });
            items.push({
                icon: 'bi bi-calendar-week',
                label: 'Посмотреть неделю',
                action: function () {
                    window.location.href = '/lessons/?mode=week&date=' + encodeURIComponent(date);
                }
            });
        }

        return items;
    }

    function getGenericMenu(el) {
        var items = [];
        var type = (el.dataset && el.dataset.pkm) || '';
        var id = (el.dataset && (el.dataset.id || el.dataset.lessonId)) || '';
        var href = {
            tutor: '/tutors/',
            task: '/tasks/',
            student: '/students/',
            lead: '/leads/'
        }[type];
        if (href && id) {
            items.push({ icon: 'bi bi-box-arrow-up-right', label: 'Открыть', action: function () {
                window.location.href = href + id;
            }});
        } else if (el.querySelector) {
            var link = el.querySelector('a[href]');
            if (link) {
                items.push({ icon: 'bi bi-box-arrow-up-right', label: 'Открыть', action: function () {
                    window.location.href = link.href;
                }});
            }
        }
        items.push({ icon: 'bi bi-clipboard', label: 'Копировать текст', action: function () {
            sendAction('copy_text', { text: (el.textContent || '').trim() });
        }});
        return items;
    }

    // ============================================
    // ОПРЕДЕЛЕНИЕ ТИПА
    // ============================================
    function resolveMenuItems(el, data) {
        var type = data.pkmType || '';
        var cls = el.classList;

        if (cls.contains('lblk') || cls.contains('mchip') || cls.contains('panel-lesson') ||
            cls.contains('lesson-item') || cls.contains('lesson-row') ||
            type === 'lesson' || type === 'lesson-row' || type === 'lesson-item' || type === 'calendar-lesson') {
            return getLessonMenu(data);
        }
        if (cls.contains('hrcell') || cls.contains('mcell') || cls.contains('mc-day') ||
            type === 'calendar-day' || type === 'day-cell' || type === 'calendar-slot') {
            return getCalendarDayMenu(data);
        }
        if (type === 'student' || type === 'student-row' || cls.contains('student-row')) {
            return getStudentMenu(data);
        }
        if (type === 'lead' || type === 'lead-row' || cls.contains('lead-row')) {
            return getLeadMenu(data);
        }
        if (type === 'kpi' || type === 'stat-row' || type === 'analytics-card' ||
            type === 'metric' || type === 'metric-block' || type === 'funnel-item' ||
            type === 'funnel-step' || cls.contains('analytics-card') ||
            cls.contains('kpi') || cls.contains('stat-row')) {
            return getMetricMenu(data);
        }
        return getGenericMenu(el);
    }

    // ============================================
    // ПОКАЗ МЕНЮ
    // ============================================
    function showContextMenu(e, el) {
        var data = getElementData(el);
        var items = resolveMenuItems(el, data);
        renderMenu(items);

        ensureMenuInBody();

        menu.style.setProperty('display', 'block', 'important');
        menu.style.setProperty('visibility', 'hidden', 'important');
        menu.style.setProperty('top', 'auto', 'important');
        menu.style.setProperty('left', 'auto', 'important');
        menu.style.setProperty('right', 'auto', 'important');
        menu.style.setProperty('bottom', 'auto', 'important');
        menu.style.setProperty('margin', '0', 'important');
        menu.classList.add('is-open');

        var menuW = menu.offsetWidth;
        var menuH = menu.offsetHeight;

        var x, y;
        if (e && typeof e.clientX === 'number' && typeof e.clientY === 'number') {
            x = e.clientX;
            y = e.clientY;
        } else {
            var rect = el.getBoundingClientRect();
            x = rect.left + rect.width / 2;
            y = rect.top + rect.height / 2;
        }

        var winW = window.innerWidth;
        var winH = window.innerHeight;
        var pad = 8;

        if (x + menuW > winW - pad) x = Math.max(pad, x - menuW);
        if (y + menuH > winH - pad) y = Math.max(pad, y - menuH);
        if (x < pad) x = pad;
        if (y < pad) y = pad;

        menu.style.setProperty('position', 'fixed', 'important');
        menu.style.setProperty('left', x + 'px', 'important');
        menu.style.setProperty('top', y + 'px', 'important');
        menu.style.setProperty('right', 'auto', 'important');
        menu.style.setProperty('bottom', 'auto', 'important');
        menu.style.setProperty('visibility', 'visible', 'important');
        menu.style.setProperty('z-index', '2147483647', 'important');

        console.log('🟣 меню открыто', { x: x, y: y, w: menuW, h: menuH, target: el.className });
    }

    function renderMenu(items) {
        menu.innerHTML = '';
        items.forEach(function (item) {
            if (item.divider) {
                var d = document.createElement('div');
                d.className = 'context-divider';
                menu.appendChild(d);
                return;
            }
            var btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'context-item' + (item.danger ? ' danger' : '') + (item.disabled ? ' disabled' : '');
            if (item.disabled) {
                btn.style.opacity = '0.5';
                btn.style.cursor = 'default';
            }
            btn.innerHTML = '<i class="' + item.icon + '"></i> <span>' + item.label + '</span>';
            if (!item.disabled) {
                btn.addEventListener('click', function (e) {
                    e.stopPropagation();
                    hideMenu();
                    if (item.action) item.action();
                });
            }
            menu.appendChild(btn);
        });
    }

    function hideMenu() {
        menu.classList.remove('is-open');
        menu.style.setProperty('display', 'none', 'important');
    }

    // ============================================
    // ИНИЦИАЛИЗАЦИЯ
    // ============================================
    var SELECTOR = [
        '[data-pkm]',
        '.hrcell', '.mcell', '.mc-day',
        '.lblk', '.mchip', '.panel-lesson', '.lesson-item',
        '.student-row', '.lead-row', '.task-row', '.tutor-row',
        '.analytics-card', '.kpi', '.stat-row',
        '.funnel-item', '.funnel-step'
    ].join(', ');

    var SKIP_SELECTOR = 'input, textarea, select, [contenteditable="true"]';

    var inited = false;
    var longPressTimer = null;

    function initPkm() {
        if (inited) return;
        inited = true;

        ensureMenuInBody();

        // ПКМ
        function tagRow(node) {
            var tr = node.closest('tr');
            if (!tr || tr.dataset.pkm) return tr;
            var link = tr.querySelector('a[href]');
            if (!link) return tr;
            var href = link.getAttribute('href') || '';
            var match = href.match(/\/(students|leads|tutors|tasks|lessons)\/(\d+)/);
            if (!match) return tr;
            var kind = { students: 'student', leads: 'lead', tutors: 'tutor', tasks: 'task', lessons: 'lesson' }[match[1]];
            tr.dataset.pkm = kind;
            tr.dataset.id = match[2];
            if (kind === 'student') tr.dataset.studentId = match[2];
            if (kind === 'lead') tr.dataset.leadId = match[2];
            return tr;
        }

        document.addEventListener('change', function (e) {
            var modal = e.target && e.target.closest ? e.target.closest('.pkm-dynamic-modal') : null;
            if (modal && e.target.name === 'outcome') applyCloseComment(modal);
        });

        document.addEventListener('contextmenu', function (e) {
            if (e.target.closest(SKIP_SELECTOR)) return;
            tagRow(e.target);
            var el = e.target.closest(SELECTOR) || e.target.closest('tr[data-pkm], .card, .kpi, .kpi-card, .section');
            if (!el) return;
            e.preventDefault();
            showContextMenu(e, el);
        }, false);

        // Alt + клик
        document.addEventListener('click', function (e) {
            if (!e.altKey) return;
            if (e.target.closest(SKIP_SELECTOR)) return;

            var el = e.target.closest(SELECTOR);
            if (!el) return;

            e.preventDefault();
            e.stopPropagation();

            if (menu.classList.contains('is-open')) {
                hideMenu();
                return;
            }

            showContextMenu(
                { clientX: e.clientX, clientY: e.clientY },
                el
            );
        }, true);

        // Long-press
        document.addEventListener('touchstart', function (e) {
            if (e.target.closest(SKIP_SELECTOR)) return;

            var el = e.target.closest(SELECTOR);
            if (!el) return;

            var touch = e.touches[0];
            var x = touch.clientX;
            var y = touch.clientY;

            longPressTimer = setTimeout(function () {
                longPressTimer = null;
                showContextMenu({ clientX: x, clientY: y }, el);
                if (navigator.vibrate) navigator.vibrate(30);
            }, 600);
        }, { passive: true });

        document.addEventListener('touchend', function () {
            if (longPressTimer) {
                clearTimeout(longPressTimer);
                longPressTimer = null;
            }
        });

        document.addEventListener('touchmove', function () {
            if (longPressTimer) {
                clearTimeout(longPressTimer);
                longPressTimer = null;
            }
        });

        // Закрытие
        document.addEventListener('click', function (e) {
            if (menu && !menu.contains(e.target)) hideMenu();
        });
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape') hideMenu();
        });
        document.addEventListener('scroll', function () {
            if (menu && menu.classList.contains('is-open')) hideMenu();
        }, true);
        window.addEventListener('resize', function () {
            if (menu) hideMenu();
        });

        console.log('🟣 ПКМ меню инициализировано, элементов:', document.querySelectorAll(SELECTOR).length);
    }

    // Экспорт
    window.PkmMenu = {
        init: initPkm,
        showToast: showToast,
        hide: hideMenu,
        sendAction: sendAction,
        showModalWithContent: showModalWithContent,
        submitPkmForm: submitPkmForm,
        openAddLesson: openAddLesson
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initPkm);
    } else {
        initPkm();
    }

    console.log('🟣 pkm-menu.js: загружен');
})();