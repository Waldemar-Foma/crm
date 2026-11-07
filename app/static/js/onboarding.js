(function () {
    'use strict';

    var STORAGE_KEY = 'crm_onboarding_completed_v1';
    var STEPS = [
        {
            target: 'calendar-grid',
            title: 'Сетка расписания',
            text: 'Здесь месяц, неделя и день. Клик по свободному часу открывает новое занятие, а плотный час показывает список уроков.'
        },
        {
            target: 'add-event-btn',
            title: 'Новое занятие и панель',
            text: '«Добавить» открывает форму. Рядом мини-календарь, заметки дня и настройки сетки.'
        },
        {
            target: 'clients-nav',
            title: 'Ученики',
            text: 'Карточки учеников, предметы и контакты. Отсюда начинается работа с клиентом.'
        },
        {
            target: 'bots-integration',
            title: 'Уведомления и боты',
            text: 'Колокольчик собирает события кабинета. Telegram и MAX подключаются в настройках профиля и дублируют те же напоминания.'
        },
        {
            target: 'user-profile',
            title: 'Профиль',
            text: 'Аватар открывает профиль: данные аккаунта, часовой пояс и настройки уведомлений.'
        },
        {
            target: 'help-docs',
            title: 'Инструкция',
            text: 'Здесь база знаний и рассказ о платформе. Этот обход можно запустить снова из меню профиля.'
        }
    ];

    var index = 0;
    var hole = null;
    var card = null;
    var running = false;

    function csrf() {
        var meta = document.querySelector('meta[name="csrf-token"]');
        return meta ? meta.getAttribute('content') : '';
    }

    function markDone() {
        localStorage.setItem(STORAGE_KEY, '1');
        fetch('/api/profile/onboarding', {
            method: 'POST',
            credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf() },
            body: '{}'
        }).catch(function () {});
    }

    function finish() {
        running = false;
        if (hole) hole.remove();
        if (card) card.remove();
        hole = null;
        card = null;
        markDone();
        if (window.PushNotifications) window.PushNotifications.showPrompt();
    }

    function targetOf(step) {
        return document.querySelector('[data-onboarding="' + step.target + '"]');
    }

    function shadeBox(top, left, width, height) {
        return 'top:' + top + 'px;left:' + left + 'px;width:' + Math.max(0, width) + 'px;height:' + Math.max(0, height) + 'px;';
    }

    function place() {
        if (!running || !card || !hole) return;
        var step = STEPS[index];
        var node = targetOf(step);
        var rect = node ? node.getBoundingClientRect() : null;
        var parts = hole.querySelectorAll('span');
        var viewW = window.innerWidth;
        var viewH = window.innerHeight;
        var pad = 6;
        var cut = rect && rect.width > 0 && rect.height > 0 && rect.bottom > 0 && rect.top < viewH && rect.right > 0 && rect.left < viewW;
        if (!cut) {
            parts[0].style.cssText = shadeBox(0, 0, viewW, viewH);
            parts[1].style.cssText = shadeBox(0, 0, 0, 0);
            parts[2].style.cssText = shadeBox(0, 0, 0, 0);
            parts[3].style.cssText = shadeBox(0, 0, 0, 0);
        } else {
            var top = Math.max(0, rect.top - pad);
            var left = Math.max(0, rect.left - pad);
            var right = Math.min(viewW, rect.right + pad);
            var bottom = Math.min(viewH, rect.bottom + pad);
            parts[0].style.cssText = shadeBox(0, 0, viewW, top);
            parts[1].style.cssText = shadeBox(top, 0, left, bottom - top);
            parts[2].style.cssText = shadeBox(top, right, viewW - right, bottom - top);
            parts[3].style.cssText = shadeBox(bottom, 0, viewW, viewH - bottom);
        }
        var box = card.getBoundingClientRect();
        var margin = 16;
        var left = margin;
        var top = Math.max(margin, (window.innerHeight - box.height) / 2);
        if (rect && rect.width > 0) {
            left = rect.left;
            top = rect.bottom + 12;
            if (top + box.height > window.innerHeight - margin) top = rect.top - box.height - 12;
            if (top < margin) top = margin;
            if (left + box.width > window.innerWidth - margin) left = window.innerWidth - box.width - margin;
            if (left < margin) left = margin;
        }
        card.style.top = top + 'px';
        card.style.left = left + 'px';
    }

    function render() {
        var step = STEPS[index];
        card.innerHTML = '';
        var count = document.createElement('div');
        count.className = 'ob-count';
        count.textContent = 'Шаг ' + (index + 1) + ' из ' + STEPS.length;
        var title = document.createElement('h3');
        title.textContent = step.title;
        var text = document.createElement('p');
        text.textContent = step.text;
        var footer = document.createElement('div');
        footer.className = 'ob-footer';
        var skip = document.createElement('button');
        skip.type = 'button';
        skip.className = 'ob-skip';
        skip.textContent = 'Пропустить';
        skip.addEventListener('click', finish);
        var actions = document.createElement('div');
        actions.className = 'ob-actions';
        if (index > 0) {
            var back = document.createElement('button');
            back.type = 'button';
            back.className = 'ob-back';
            back.textContent = 'Назад';
            back.addEventListener('click', function () {
                index -= 1;
                render();
            });
            actions.appendChild(back);
        }
        var next = document.createElement('button');
        next.type = 'button';
        next.className = 'ob-next';
        next.textContent = index === STEPS.length - 1 ? 'Завершить' : 'Далее';
        next.addEventListener('click', function () {
            if (index === STEPS.length - 1) finish();
            else {
                index += 1;
                var node = targetOf(STEPS[index]);
                if (node && node.scrollIntoView) node.scrollIntoView({ block: 'nearest', inline: 'nearest' });
                render();
            }
        });
        actions.appendChild(next);
        footer.appendChild(skip);
        footer.appendChild(actions);
        card.appendChild(count);
        card.appendChild(title);
        card.appendChild(text);
        card.appendChild(footer);
        place();
    }

    function start() {
        if (!window.CRM_AUTH || running) return;
        var existing = document.querySelector('.pp-prompt');
        if (existing) existing.remove();
        running = true;
        index = 0;
        hole = document.createElement('div');
        hole.className = 'ob-shade';
        hole.innerHTML = '<span></span><span></span><span></span><span></span>';
        card = document.createElement('div');
        card.className = 'ob-card';
        card.setAttribute('role', 'dialog');
        document.body.appendChild(hole);
        document.body.appendChild(card);
        var first = targetOf(STEPS[0]);
        if (first && first.scrollIntoView) first.scrollIntoView({ block: 'nearest', inline: 'nearest' });
        render();
    }

    window.Onboarding = {
        start: start,
        restart: function () {
            localStorage.removeItem(STORAGE_KEY);
            if (hole) hole.remove();
            if (card) card.remove();
            hole = null;
            card = null;
            running = false;
            start();
        }
    };

    window.addEventListener('resize', place);
    window.addEventListener('scroll', place, true);

    document.addEventListener('DOMContentLoaded', function () {
        if (!window.CRM_AUTH) return;
        if (localStorage.getItem(STORAGE_KEY) === '1') {
            if (window.PushNotifications) window.PushNotifications.showPrompt();
            return;
        }
        var began = Date.now();
        fetch('/api/profile/', { credentials: 'same-origin' })
            .then(function (response) { return response.json(); })
            .then(function (profile) {
                if (profile && profile.isOnboarded) {
                    localStorage.setItem(STORAGE_KEY, '1');
                    if (window.PushNotifications) window.PushNotifications.showPrompt();
                    return;
                }
                setTimeout(start, Math.max(0, 800 - (Date.now() - began)));
            })
            .catch(function () {
                setTimeout(start, 800);
            });
    });
})();
