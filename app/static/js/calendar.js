(function () {
    'use strict';

    const grid = document.getElementById('calGrid');
    const panel = document.getElementById('calPanel');
    if (!grid) return;

    const csrf = (document.querySelector('meta[name="csrf-token"]') || {}).content || '';
    function reinitPkm() {
        if (window.PkmMenu && typeof window.PkmMenu.init === 'function') {
            window.PkmMenu.init();
        }
    }
    function buildUrl(state, extra) {
        const p = new URLSearchParams();
        p.set('mode', state.mode);
        p.set('date', state.date);
        p.set('filter', state.filter || 'all');
        if (state.tutorId) p.set('tutor_id', state.tutorId);
        if (extra) for (const k in extra) p.set(k, extra[k]);
        return '/lessons/?' + p.toString();
    }

    async function loadHead(state) {
        const res = await fetch(buildUrl(state, { _partial: 'head' }), {
            credentials: 'same-origin'
        });
        if (!res.ok) return console.error('head', res.status);
        const head = document.getElementById('calHead');
        if (head) head.innerHTML = await res.text();
    }

    async function loadGrid(state) {
        const res = await fetch(buildUrl(state, { _partial: 'grid' }), {
            credentials: 'same-origin'
        });
        if (!res.ok) return console.error('grid', res.status);
        grid.innerHTML = await res.text();
        reinitPkm();
    }

    async function loadPanel(state, extra) {
        const params = new URLSearchParams({
            mode: state.mode,
            date: state.date,
            filter: state.filter || 'all',
            ...(state.tutorId ? { tutor_id: state.tutorId } : {}),
            ...(extra || {}),
        });
        const res = await fetch('/lessons/_panel?' + params.toString(), {
            credentials: 'same-origin'
        });
        if (!res.ok) return console.error('panel', res.status);
        panel.innerHTML = await res.text();
        reinitPkm();
    }

    async function refresh(state) {
        window.CAL_STATE = state;
        await Promise.all([
            loadHead(state),
            loadGrid(state),
            loadPanel(state),
        ]);
    }

    // ---------- Глобальные клики ----------
    document.addEventListener('click', function (e) {
        // Переключение режима
        const modeLink = e.target.closest('[data-cal-mode]');
        if (modeLink) {
            e.preventDefault();
            refresh({ ...window.CAL_STATE, mode: modeLink.dataset.calMode });
            return;
        }

        // Кнопка "Добавить"
        if (e.target.closest('[data-cal-add]')) {
            e.preventDefault();
            loadPanel(window.CAL_STATE, { create: '1' });
            return;
        }

        // Отмена в панели
        if (e.target.closest('[data-panel-cancel]')) {
            e.preventDefault();
            loadPanel(window.CAL_STATE);
            return;
        }

        // Пустая ячейка — создать занятие
        const cell = e.target.closest('.hrcell');
        if (cell && !e.target.closest('.lblk')) {
            e.preventDefault();
            loadPanel(window.CAL_STATE, {
                create: '1',
                date: cell.dataset.day,
                time: String(cell.dataset.hour).padStart(2, '0') + ':00',
            });
            return;
        }

        // Пустая ячейка месяца — открыть день
        const mcell = e.target.closest('.mcell');
        if (mcell && !e.target.closest('.mchip')) {
            refresh({ ...window.CAL_STATE, mode: 'day', date: mcell.dataset.day });
            return;
        }

        // Клик по занятию — открыть панель занятия
        const lesson = e.target.closest('[data-lesson-id]');
        if (lesson && !e.target.closest('.hrcell')) {
            e.preventDefault();
            loadPanel(window.CAL_STATE, { lesson_id: lesson.dataset.lessonId });
            return;
        }
    });

    // ---------- Смена фильтра репетитора ----------
    document.addEventListener('change', function (e) {
        if (e.target && e.target.id === 'tutorFilter') {
            refresh({ ...window.CAL_STATE, tutorId: e.target.value || null });
        }
    });

    // ---------- Отправка форм панели через fetch ----------
    panel.addEventListener('submit', async function (e) {
        e.preventDefault();
        const form = e.target;
        const headers = {};
        if (csrf) headers['X-CSRFToken'] = csrf;

        const res = await fetch(form.action, {
            method: 'POST',
            body: new FormData(form),
            credentials: 'same-origin',
            headers: headers,
        });
        if (res.redirected || res.ok) {
            await refresh(window.CAL_STATE);
        } else {
            console.error('submit', res.status);
        }
    });
    window.Calendar = {
        refresh: function () {
            if (window.CAL_STATE) return refresh(window.CAL_STATE);
        }
    };
    reinitPkm();
})();