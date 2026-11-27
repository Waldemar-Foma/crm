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
        if (state.suppressUntil && performance.now() < state.suppressUntil) return;
        if (state.index >= TOTAL) {
            close();
            return;
        }
        state.index += 1;
        render();
        startProgress();
    }

    function prev() {
        if (state.suppressUntil && performance.now() < state.suppressUntil) return;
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
        const card = function () { return document.querySelector('#storiesModal .stories-card'); };
        let active = false;
        let axis = '';
        let startX = 0;
        let startY = 0;
        let lastX = 0;
        let lastT = 0;
        let velocity = 0;
        let offset = 0;
        let frame = 0;

        function rubber(x) {
            const limit = Math.min(window.innerWidth * 0.42, 180);
            const abs = Math.abs(x);
            if (abs <= limit) return x;
            const extra = abs - limit;
            return Math.sign(x) * (limit + (1 - Math.exp(-extra / 90)) * 70);
        }

        function place(x, animate) {
            const el = card();
            if (!el) return;
            el.style.transition = animate ? '' : 'none';
            el.style.transform = 'translate3d(' + x + 'px,0,0)';
        }

        function glide(from, to, speed, done) {
            if (frame) cancelAnimationFrame(frame);
            let x = from;
            let v = speed;
            function step() {
                if (active) {
                    frame = 0;
                    return;
                }
                v = v * 0.78 + (to - x) * 0.22;
                x += v;
                place(x, false);
                if (Math.abs(to - x) < 0.6 && Math.abs(v) < 0.6) {
                    const el = card();
                    if (el) {
                        el.style.transition = '';
                        el.style.transform = '';
                    }
                    frame = 0;
                    if (done) done();
                    return;
                }
                frame = requestAnimationFrame(step);
            }
            frame = requestAnimationFrame(step);
        }

        document.addEventListener('touchstart', function (e) {
            if (!state.isOpen || e.touches.length !== 1) return;
            if (frame) cancelAnimationFrame(frame);
            const t = e.touches[0];
            active = true;
            axis = '';
            startX = lastX = t.clientX;
            startY = t.clientY;
            lastT = performance.now();
            velocity = 0;
            offset = 0;
            stopProgress();
        }, { passive: true });

        document.addEventListener('touchmove', function (e) {
            if (!active || !state.isOpen) return;
            const t = e.touches[0];
            const totalX = t.clientX - startX;
            const totalY = t.clientY - startY;
            if (!axis) {
                if (Math.abs(totalX) < 8 && Math.abs(totalY) < 8) return;
                axis = Math.abs(totalX) > Math.abs(totalY) ? 'x' : 'y';
            }
            if (axis === 'y') return;
            if (e.cancelable) e.preventDefault();
            const now = performance.now();
            velocity = (t.clientX - lastX) / Math.max(1, now - lastT);
            lastX = t.clientX;
            lastT = now;
            offset = totalX;
            place(rubber(offset), false);
        }, { passive: false });

        document.addEventListener('touchend', function () {
            if (!active) return;
            active = false;
            if (axis !== 'x') {
                startProgress();
                return;
            }
            state.suppressUntil = performance.now() + 450;
            const width = window.innerWidth || 1;
            const from = rubber(offset);
            const flick = Math.abs(velocity) > 0.55;
            const passed = Math.abs(offset) > width * 0.28;
            const forward = (flick && velocity < 0) || (!flick && offset < 0 && passed);
            const backward = (flick && velocity > 0) || (!flick && offset > 0 && passed);
            if (forward) {
                glide(from, -width, velocity * 18, function () {
                    state.suppressUntil = 0;
                    if (state.index >= TOTAL) close();
                    else next();
                });
            } else if (backward && state.index > 1) {
                glide(from, width, velocity * 18, function () {
                    state.suppressUntil = 0;
                    prev();
                });
            } else {
                glide(from, 0, velocity * 18, startProgress);
            }
            axis = '';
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