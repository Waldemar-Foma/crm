// ============================================================
// STORIES.JS — просмотрщик сторис
// ============================================================

(function () {
    'use strict';

    const TOTAL = 5;
    const DURATION = 6000;          // 6 секунд на карточку
    const BASE_URL = '/static/images/stories/stories_';

    const state = {
        index: 1,                   // текущая карточка (1..TOTAL)
        timer: null,
        progressStart: 0,
        rafId: null,
        isOpen: false,
    };

    function el(id) { return document.getElementById(id); }

    function getModal()   { return el('storiesModal'); }
    function getImage()   { return el('storiesImage'); }
    function getCounter() { return el('storiesCounter'); }
    function getBars()    { return document.querySelectorAll('.stories-progress__bar'); }

    // ============================================================
    // РЕНДЕР
    // ============================================================
    function render() {
        const img = getImage();
        const counter = getCounter();
        if (!img) return;

        img.classList.add('is-swap');
        img.onload = function () { img.classList.remove('is-swap'); };
        img.src = BASE_URL + state.index + '.webp';
        img.alt = 'История ' + state.index;

        if (counter) {
            counter.textContent = state.index + ' / ' + TOTAL;
        }

        updateBars();
        updateArrows();
    }

    function updateBars() {
        const bars = getBars();
        bars.forEach(function (bar) {
            const idx = parseInt(bar.dataset.index, 10);
            const span = bar.querySelector('span');
            bar.classList.remove('is-active', 'is-viewed');
            if (!span) return;
            if (idx < state.index) {
                bar.classList.add('is-viewed');
                span.style.width = '100%';
            } else if (idx === state.index) {
                bar.classList.add('is-active');
                span.style.width = '0%';
            } else {
                span.style.width = '0%';
            }
        });
    }

    function go(index) {
        const nextIndex = Math.max(1, Math.min(TOTAL, index));
        if (nextIndex === state.index && state.isOpen) return;
        state.index = nextIndex;
        render();
        startProgress();
    }

    function updateArrows() {
        const prev = document.querySelector('.stories-arrow--prev');
        const next = document.querySelector('.stories-arrow--next');
        if (prev) prev.classList.toggle('is-hidden', state.index <= 1);
        if (next) next.classList.toggle('is-hidden', state.index >= TOTAL);
    }

    // ============================================================
    // ТАЙМЕР / ПРОГРЕСС
    // ============================================================
    function startProgress() {
        stopProgress();

        const activeBar = document.querySelector('.stories-progress__bar.is-active span');
        if (!activeBar) return;

        state.progressStart = performance.now();

        function tick(now) {
            const elapsed = now - state.progressStart;
            const percent = Math.min(100, (elapsed / DURATION) * 100);
            activeBar.style.width = percent + '%';

            if (percent >= 100) {
                stopProgress();
                next();
                return;
            }
            state.rafId = requestAnimationFrame(tick);
        }

        state.rafId = requestAnimationFrame(tick);
    }

    function stopProgress() {
        if (state.rafId) {
            cancelAnimationFrame(state.rafId);
            state.rafId = null;
        }
        if (state.timer) {
            clearTimeout(state.timer);
            state.timer = null;
        }
    }

    // ============================================================
    // НАВИГАЦИЯ
    // ============================================================
    function next() {
        if (state.index >= TOTAL) {
            close();
            return;
        }
        state.index += 1;
        render();
        startProgress();
    }

    function prev() {
        if (state.index <= 1) return;
        state.index -= 1;
        render();
        startProgress();
    }

    // ============================================================
    // ОТКРЫТИЕ / ЗАКРЫТИЕ
    // ============================================================
    function open() {
        const modal = getModal();
        if (!modal) {
            console.warn('storiesModal не найден в DOM');
            return;
        }

        state.index = 1;
        state.isOpen = true;

        modal.classList.add('is-open');
        modal.setAttribute('aria-hidden', 'false');
        document.body.style.overflow = 'hidden';

        // Предзагрузка всех картинок (чтобы не было мигания)
        for (let i = 1; i <= TOTAL; i++) {
            const pre = new Image();
            pre.src = BASE_URL + i + '.webp';
        }

        render();

        // Небольшая задержка, чтобы браузер отрисовал бары
        setTimeout(startProgress, 50);
    }

    function close() {
        const modal = getModal();
        if (!modal) return;

        state.isOpen = false;
        stopProgress();

        modal.classList.remove('is-open');
        modal.setAttribute('aria-hidden', 'true');
        document.body.style.overflow = '';
    }

    // ============================================================
    // КЛАВИАТУРА
    // ============================================================
    document.addEventListener('keydown', function (e) {
        if (!state.isOpen) return;

        if (e.key === 'Escape') {
            close();
        } else if (e.key === 'ArrowRight') {
            next();
        } else if (e.key === 'ArrowLeft') {
            prev();
        }
    });

    // ============================================================
    // КЛИК ПО ФОНУ ЗАКРЫВАЕТ
    // ============================================================
    document.addEventListener('click', function (e) {
        const modal = getModal();
        if (!modal || !state.isOpen) return;

        // клик именно по фону (не по карточке, не по кнопкам)
        if (e.target === modal || e.target.classList.contains('stories-stage')) {
            close();
        }
    });

    // ============================================================
    // СВАЙПЫ (мобильные)
    // ============================================================
    (function initSwipe() {
        let startX = 0;
        let startY = 0;
        let tracking = false;

        document.addEventListener('touchstart', function (e) {
            if (!state.isOpen) return;
            const t = e.touches[0];
            startX = t.clientX;
            startY = t.clientY;
            tracking = true;
        }, { passive: true });

        document.addEventListener('touchend', function (e) {
            if (!state.isOpen || !tracking) return;
            tracking = false;

            const t = e.changedTouches[0];
            const dx = t.clientX - startX;
            const dy = t.clientY - startY;

            // Горизонтальный свайп
            if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy)) {
                if (dx < 0) next();
                else prev();
            }
        }, { passive: true });
    })();

    // ============================================================
    // ЭКСПОРТ
    // ============================================================
    window.Stories = {
        open: open,
        close: close,
        next: next,
        prev: prev,
        go: go,
    };

    console.log('✅ stories.js загружен');
})();