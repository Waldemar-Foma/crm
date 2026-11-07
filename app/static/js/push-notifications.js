(function () {
    'use strict';

    var DISMISS_KEY = 'push_prompt_dismissed_at';
    var WEEK = 7 * 24 * 60 * 60 * 1000;
    var promptEl = null;

    function csrf() {
        var meta = document.querySelector('meta[name="csrf-token"]');
        return meta ? meta.getAttribute('content') : '';
    }

    function isIOS() {
        return /iPad|iPhone|iPod/.test(navigator.userAgent);
    }

    function isStandalone() {
        return window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true;
    }

    function permission() {
        if (isIOS() && !isStandalone()) return 'ios-needs-install';
        if (!('Notification' in window) || !('serviceWorker' in navigator) || !('PushManager' in window)) {
            return 'unsupported';
        }
        if (Notification.permission === 'granted') return 'granted';
        if (Notification.permission === 'denied') return 'denied';
        return 'default';
    }

    function dismissed() {
        var raw = localStorage.getItem(DISMISS_KEY);
        if (!raw) return false;
        var at = Number(raw);
        return !isNaN(at) && (Date.now() - at) < WEEK;
    }

    function dismiss() {
        localStorage.setItem(DISMISS_KEY, String(Date.now()));
        if (promptEl) {
            promptEl.remove();
            promptEl = null;
        }
    }

    function urlBase64ToUint8Array(value) {
        var padding = '='.repeat((4 - value.length % 4) % 4);
        var base64 = (value + padding).replace(/-/g, '+').replace(/_/g, '/');
        var raw = atob(base64);
        var out = new Uint8Array(raw.length);
        for (var i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
        return out;
    }

    function registerWorker() {
        if (!('serviceWorker' in navigator)) return Promise.reject(new Error('Браузер не поддерживает service worker'));
        return navigator.serviceWorker.register('/sw.js', { scope: '/' }).then(function () {
            return navigator.serviceWorker.ready;
        });
    }

    function subscribeToPush(sendTest) {
        var state = permission();
        if (state === 'ios-needs-install') return Promise.resolve(state);
        if (state === 'unsupported') {
            if (window.showToast) window.showToast('Этот браузер не умеет присылать пуш-уведомления', 'warning');
            return Promise.resolve(state);
        }
        if (state === 'denied') {
            fillSlots();
            if (window.showToast) window.showToast('Уведомления заблокированы в настройках сайта', 'warning');
            return Promise.resolve(state);
        }
        var ask = state === 'granted' ? Promise.resolve('granted') : Notification.requestPermission();
        return ask.then(function (result) {
            if (result !== 'granted') {
                fillSlots();
                hidePrompt();
                return result === 'denied' ? 'denied' : 'default';
            }
            return registerWorker().then(function (registration) {
                return fetch('/api/push/vapid-public-key', { credentials: 'same-origin' })
                    .then(function (response) { return response.json(); })
                    .then(function (config) {
                        if (!config.publicKey) throw new Error('Сервер не отдал ключ уведомлений');
                        return registration.pushManager.subscribe({
                            userVisibleOnly: true,
                            applicationServerKey: urlBase64ToUint8Array(config.publicKey)
                        });
                    });
            }).then(function (subscription) {
                return fetch('/api/push/subscribe', {
                    method: 'POST',
                    credentials: 'same-origin',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrf()
                    },
                    body: JSON.stringify(Object.assign(subscription.toJSON(), { notify: !!sendTest }))
                }).then(function (response) {
                    return response.json().catch(function () { return {}; }).then(function (data) {
                        if (!response.ok) throw new Error((data && data.error) || 'Не удалось сохранить подписку');
                        return data;
                    });
                });
            }).then(function (data) {
                hidePrompt();
                fillSlots();
                if (data && data.push_error) {
                    try {
                        new Notification('TutorDesk', { body: 'Браузерные уведомления включены', icon: '/icons/icon-192.png' });
                    } catch (error) { /* браузер сам отклонил локальный показ */ }
                }
                if (window.showToast) window.showToast('Уведомления браузера включены', 'success');
                return 'granted';
            });
        }).catch(function (error) {
            if (window.showToast) window.showToast((error && error.message) || 'Не удалось включить уведомления', 'danger');
            fillSlots();
            return permission();
        });
    }

    function hidePrompt() {
        if (promptEl) {
            promptEl.remove();
            promptEl = null;
        }
    }

    function button(className, text, handler) {
        var node = document.createElement('button');
        node.type = 'button';
        node.className = className;
        node.textContent = text;
        node.addEventListener('click', handler);
        return node;
    }

    function showPrompt() {
        var state = permission();
        if (state !== 'default' && state !== 'ios-needs-install') return;
        if (dismissed() || promptEl || document.querySelector('.ob-card')) return;
        promptEl = document.createElement('aside');
        promptEl.className = 'pp-prompt';
        promptEl.setAttribute('role', 'dialog');
        var title = document.createElement('h3');
        var text = document.createElement('p');
        if (state === 'ios-needs-install') {
            title.textContent = 'Уведомления на iPhone';
            text.textContent = 'Чтобы получать пуш-уведомления на iPhone (помимо Telegram и MAX), добавьте сайт на экран Домой: нажмите иконку «Поделиться» (квадрат со стрелкой вверх внизу браузера) и выберите «На экран Домой» ➕, затем откройте приложение.';
            promptEl.appendChild(title);
            promptEl.appendChild(text);
            promptEl.appendChild(button('pp-go', 'Понятно', dismiss));
        } else {
            title.textContent = 'Включите уведомления на устройстве 🔔';
            text.textContent = 'Разрешите браузерные пуш-уведомления, чтобы мгновенно получать напоминания об уроках и изменениях в расписании прямо на телефон или ПК — а не только в Telegram и MAX.';
            promptEl.appendChild(title);
            promptEl.appendChild(text);
            promptEl.appendChild(button('pp-go', 'Разрешить уведомления', function () {
                subscribeToPush(true);
            }));
            promptEl.appendChild(button('pp-later', 'Пока получать только в ТГ / MAX', dismiss));
        }
        document.body.appendChild(promptEl);
    }

    function fillSlots() {
        var state = permission();
        document.querySelectorAll('[data-push-slot]').forEach(function (slot) {
            if (state === 'denied') {
                slot.innerHTML = '<div class="pp-denied">Уведомления заблокированы в браузере. Чтобы получать их не только в Telegram и MAX, разрешите уведомления в настройках сайта (иконка замка в адресной строке).</div>';
                return;
            }
            if (state === 'ios-needs-install') {
                slot.innerHTML = '<div class="pp-denied">На iPhone пуш работает после добавления сайта на экран «Домой».</div>';
                return;
            }
            if (state === 'unsupported') {
                slot.innerHTML = '';
                return;
            }
            slot.innerHTML = '<button type="button" class="btn btn-secondary btn-sm pp-enable">Включить уведомления браузера</button>';
            slot.querySelector('.pp-enable').addEventListener('click', function () {
                subscribeToPush(true);
            });
        });
    }

    window.PushNotifications = {
        permission: permission,
        subscribeToPush: subscribeToPush,
        dismiss: dismiss,
        showPrompt: showPrompt,
        fillSlots: fillSlots
    };

    if (window.CRM_AUTH) {
        registerWorker().catch(function () {});
        document.addEventListener('DOMContentLoaded', function () {
            fillSlots();
            if (permission() === 'granted') subscribeToPush();
        });
    }
})();
