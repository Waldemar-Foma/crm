(function() {
    'use strict';

    // ============================================
    // HELPERS
    // ============================================
    function getCsrfToken() {
        var meta = document.querySelector('meta[name="csrf-token"]');
        return meta ? meta.getAttribute('content') : '';
    }

    // ============================================
    // УВЕДОМЛЕНИЯ
    // ============================================

    window.toggleNotifications = function() {
        var panel = document.getElementById('notificationsPanel');
        if (!panel) return;

        if (panel.classList.contains('active')) {
            panel.classList.remove('active');
        } else {
            panel.classList.add('active');
            loadNotifications('unread');
        }
    };

    window.closeNotifications = function() {
        var panel = document.getElementById('notificationsPanel');
        if (panel) panel.classList.remove('active');
    };

    function loadNotifications(filter) {
        filter = filter || 'unread';
        var list = document.getElementById('notificationsList');
        if (!list) return;

        list.innerHTML = `
            <div style="text-align:center; padding:40px 20px; color:var(--text-muted);">
                <i class="bi bi-arrow-repeat" style="font-size:32px; display:block; margin-bottom:8px; animation: spin 1s linear infinite;"></i>
                <span style="font-size:14px;">Загрузка...</span>
            </div>
        `;

        fetch('/api/notifications/?filter=' + filter, { credentials: 'same-origin' })
            .then(function(response) {
                if (!response.ok) throw new Error('Ошибка загрузки');
                return response.json();
            })
            .then(function(data) {
                var notifications = data.notifications || [];

                if (notifications.length === 0) {
                    list.innerHTML =
                        '<div class="empty-state">' +
                            '<i class="bi bi-inbox"></i>' +
                            '<p>Нет уведомлений</p>' +
                        '</div>';
                } else {
                    list.innerHTML = notifications.map(function(notif) {
                        var iconMap = {
                            'info': 'bi bi-info-circle',
                            'success': 'bi bi-check-circle',
                            'warning': 'bi bi-exclamation-triangle',
                            'danger': 'bi bi-x-circle',
                            'primary': 'bi bi-star'
                        };
                        var iconClass = iconMap[notif.type] || 'bi bi-bell';
                        var iconType = notif.type || 'info';
                        var badgeClass = notif.is_read ? 'read' : 'unread';
                        var time = notif.created_at ? formatTime(notif.created_at) : '';

                        return (
                            '<div class="notification-item" data-id="' + notif.id + '" onclick="window.markRead(' + notif.id + ')">' +
                                '<div class="notif-icon ' + iconType + '">' +
                                    '<i class="' + iconClass + '"></i>' +
                                '</div>' +
                                '<div class="notif-content">' +
                                    '<div class="title">' + (notif.title || 'Уведомление') + '</div>' +
                                    '<div class="desc">' + (notif.message || '') + '</div>' +
                                    (time ? '<div class="time"><i class="bi bi-clock"></i> ' + time + '</div>' : '') +
                                    (notif.link ? '<a href="' + notif.link + '" class="notif-link" onclick="event.stopPropagation();">Подробнее →</a>' : '') +
                                '</div>' +
                                '<div class="notif-badge ' + badgeClass + '"></div>' +
                            '</div>'
                        );
                    }).join('');
                }

                updateBadge();
            })
            .catch(function(error) {
                console.error('Ошибка загрузки уведомлений:', error);
                list.innerHTML =
                    '<div style="text-align:center; padding:40px 20px; color:var(--danger);">' +
                        '<i class="bi bi-exclamation-triangle" style="font-size:32px; display:block; margin-bottom:8px;"></i>' +
                        '<span style="font-size:14px;">Ошибка загрузки</span>' +
                        '<button onclick="loadNotifications(\'unread\')" class="btn btn-sm btn-primary" style="margin-top:12px;">' +
                            '<i class="bi bi-arrow-repeat"></i> Повторить' +
                        '</button>' +
                    '</div>';
            });
    }

    function formatTime(isoString) {
        var date = window.parseUtc ? window.parseUtc(isoString) : new Date(isoString);
        if (!date) return '';
        var now = new Date();
        var diff = Math.floor((now - date) / 1000);

        if (diff < 60) return 'только что';
        if (diff < 3600) return Math.floor(diff / 60) + ' минут назад';
        if (diff < 86400) return Math.floor(diff / 3600) + ' часов назад';
        if (diff < 172800) return 'вчера';
        if (diff < 604800) return Math.floor(diff / 86400) + ' дней назад';

        try {
            return new Intl.DateTimeFormat('ru-RU', {
                timeZone: window.USER_TIMEZONE || 'Europe/Moscow',
                day: 'numeric',
                month: 'short'
            }).format(date);
        } catch (e) {
            return date.toLocaleDateString('ru-RU', { day: 'numeric', month: 'short' });
        }
    }

    window.updateBadge = function() {
        fetch('/api/notifications/count', { credentials: 'same-origin' })
            .then(function(response) {
                if (!response.ok) throw new Error('Ошибка счетчика');
                return response.json();
            })
            .then(function(data) {
                var count = data.count || 0;
                var badge = document.getElementById('notificationBadge');
                var countEl = document.getElementById('notificationCount');

                if (count > 0) {
                    if (badge) {
                        badge.style.display = 'inline-block';
                        badge.textContent = count > 99 ? '99+' : count;
                    }
                    if (countEl) {
                        countEl.style.display = 'inline-block';
                        countEl.textContent = count;
                    }
                } else {
                    if (badge) badge.style.display = 'none';
                    if (countEl) countEl.style.display = 'none';
                }
            })
            .catch(function(error) {
                console.error('Ошибка обновления счетчика:', error);
            });
    };

    window.markRead = function(id) {
        fetch('/api/notifications/' + id + '/read', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCsrfToken()
            },
            credentials: 'same-origin',
            body: '{}'
        })
            .then(function(response) {
                if (!response.ok) throw new Error('Ошибка отметки');
                return response.json();
            })
            .then(function() {
                loadNotifications('unread');
            })
            .catch(function(error) {
                console.error('Ошибка:', error);
            });
    };

    window.markAllRead = function() {
        fetch('/api/notifications/read-all', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCsrfToken()
            },
            credentials: 'same-origin',
            body: '{}'
        })
            .then(function(response) {
                if (!response.ok) throw new Error('Ошибка отметки');
                return response.json();
            })
            .then(function() {
                loadNotifications('unread');
                if (window.showToast) window.showToast('Все уведомления прочитаны', 'success');
            })
            .catch(function(error) {
                console.error('Ошибка:', error);
            });
    };

    window.loadAllNotifications = function() {
        loadNotifications('all');
        var header = document.querySelector('#notificationsPanel .modal-header h3');
        if (header) {
            header.innerHTML = '<i class="bi bi-bell-fill" style="color:var(--primary);"></i> Все уведомления';
        }
    };

    // ============================================
    // TOAST И ДИАЛОГИ ВМЕСТО alert / confirm / prompt
    // ============================================
    window.showToast = function(message, type) {
        type = type || 'info';
        if (type === 'error') type = 'danger';
        var container = document.getElementById('flashContainer');
        if (!container) return;

        var iconMap = {
            'success': 'bi-check-circle-fill',
            'warning': 'bi-exclamation-triangle-fill',
            'danger': 'bi-x-circle-fill',
            'info': 'bi-info-circle-fill'
        };
        var toast = document.createElement('div');
        toast.className = 'flash-toast flash-' + type;
        toast.innerHTML =
            '<i class="bi ' + (iconMap[type] || 'bi-info-circle-fill') + '"></i> ' +
            '<span></span>' +
            '<button type="button" class="flash-close">&times;</button>';
        toast.querySelector('span').textContent = message == null ? '' : String(message);
        toast.querySelector('.flash-close').addEventListener('click', function () {
            toast.remove();
        });
        container.appendChild(toast);

        setTimeout(function() {
            if (!toast.parentElement) return;
            toast.classList.add('is-leaving');
            setTimeout(function () { toast.remove(); }, 280);
        }, 2600);
    };

    window.enhanceSelects = function (scope) {
        var root = scope || document;
        root.querySelectorAll('select').forEach(function (native) {
            if (native.multiple || native.size > 1 || native.dataset.dsSkip === '1') return;
            if (native.classList.contains('f') || native.classList.contains('pf-input') || native.id === 'tutorFilter') return;
            if (native.closest('.calhead, .calwrap, #calPanel, #calGrid, .wkgrid, .daygrid')) return;
            var wrap = native.closest('.ds-select');
            if (!wrap) {
                wrap = document.createElement('div');
                wrap.className = 'ds-select';
                native.parentNode.insertBefore(wrap, native);
                wrap.appendChild(native);
            }
            if (wrap.querySelector('.ds-select__trigger')) return;
            native.classList.add('ds-select__native');
            var trigger = document.createElement('button');
            trigger.type = 'button';
            trigger.className = 'ds-select__trigger';
            trigger.setAttribute('aria-haspopup', 'listbox');
            trigger.setAttribute('aria-expanded', 'false');
            trigger.innerHTML = '<span class="ds-select__value"></span><i class="bi bi-chevron-down"></i>';
            var valueEl = trigger.querySelector('.ds-select__value');
            var menu = document.createElement('div');
            menu.className = 'ds-select__menu';
            menu.setAttribute('role', 'listbox');
            wrap.appendChild(trigger);
            wrap.appendChild(menu);

            function paint() {
                var current = native.options[native.selectedIndex];
                valueEl.textContent = current ? current.text : '';
                menu.innerHTML = '';
                Array.prototype.forEach.call(native.options, function (option) {
                    var item = document.createElement('button');
                    item.type = 'button';
                    item.className = 'ds-select__option' + (option.selected ? ' is-selected' : '');
                    item.setAttribute('role', 'option');
                    item.dataset.value = option.value;
                    item.innerHTML = '<span></span><i class="bi bi-check2"></i>';
                    item.querySelector('span').textContent = option.text;
                    item.addEventListener('click', function () {
                        native.value = option.value;
                        wrap.classList.remove('is-open');
                        trigger.setAttribute('aria-expanded', 'false');
                        native.dispatchEvent(new Event('change', { bubbles: true }));
                        paint();
                        if (wrap.dataset.submit === '1' && native.form) native.form.submit();
                    });
                    menu.appendChild(item);
                });
            }
            function placeMenu() {
                if (!wrap.classList.contains('is-open') || !wrap.closest('.cm-side')) {
                    menu.style.position = '';
                    menu.style.top = '';
                    menu.style.left = '';
                    menu.style.width = '';
                    menu.style.bottom = '';
                    return;
                }
                var rect = trigger.getBoundingClientRect();
                var below = window.innerHeight - rect.bottom;
                menu.style.position = 'fixed';
                menu.style.left = rect.left + 'px';
                menu.style.width = rect.width + 'px';
                menu.style.zIndex = '80';
                if (below < 220 && rect.top > below) {
                    menu.style.top = 'auto';
                    menu.style.bottom = (window.innerHeight - rect.top + 6) + 'px';
                } else {
                    menu.style.bottom = 'auto';
                    menu.style.top = (rect.bottom + 6) + 'px';
                }
            }
            trigger.addEventListener('click', function (event) {
                event.stopPropagation();
                var willOpen = !wrap.classList.contains('is-open');
                document.querySelectorAll('.ds-select.is-open').forEach(function (node) {
                    if (node !== wrap) node.classList.remove('is-open');
                });
                wrap.classList.toggle('is-open', willOpen);
                trigger.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
                placeMenu();
            });
            paint();
        });
    };
    document.addEventListener('click', function (event) {
        if (!event.target.closest('.ds-select')) {
            document.querySelectorAll('.ds-select.is-open').forEach(function (node) {
                node.classList.remove('is-open');
            });
        }
    });
    window.addEventListener('scroll', function () {
        document.querySelectorAll('.cm-side .ds-select.is-open').forEach(function (node) {
            node.classList.remove('is-open');
            var trigger = node.querySelector('.ds-select__trigger');
            if (trigger) trigger.setAttribute('aria-expanded', 'false');
        });
    }, true);
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', function () { window.enhanceSelects(); });
    } else {
        window.enhanceSelects();
    }

    window.crmConfirm = function (message, options) {
        return openCrmDialog(Object.assign({
            mode: 'confirm',
            title: 'Подтверждение',
            message: message,
            okText: 'Подтвердить'
        }, options || {}));
    };

    window.crmPrompt = function (message, options) {
        return openCrmDialog(Object.assign({
            mode: 'prompt',
            title: 'Введите значение',
            message: message,
            okText: 'Продолжить',
            placeholder: '',
            minLength: 0
        }, options || {}));
    };

    window.crmConfirmSubmit = function (event, message) {
        var form = event.target;
        if (form.dataset.confirmed === '1') return true;
        event.preventDefault();
        window.crmConfirm(message, { danger: true, okText: 'Отменить занятие' }).then(function (ok) {
            if (!ok) return;
            form.dataset.confirmed = '1';
            if (form.requestSubmit) form.requestSubmit();
            else form.submit();
        });
        return false;
    };

    function openCrmDialog(options) {
        var modal = document.getElementById('crmDialog');
        var heading = document.getElementById('crmDialogHeading');
        var text = document.getElementById('crmDialogText');
        var input = document.getElementById('crmDialogInput');
        var hint = document.getElementById('crmDialogHint');
        var ok = document.getElementById('crmDialogOk');
        var icon = document.getElementById('crmDialogIcon');
        if (!modal || !ok) {
            if (options.mode === 'prompt') return Promise.resolve(null);
            return Promise.resolve(false);
        }
        return new Promise(function (resolve) {
            var settled = false;
            function finish(value) {
                if (settled) return;
                settled = true;
                modal.classList.remove('active');
                document.removeEventListener('keydown', onKey);
                resolve(value);
            }
            function onKey(event) {
                if (event.key === 'Escape') finish(options.mode === 'prompt' ? null : false);
                if (event.key === 'Enter' && options.mode === 'prompt' && document.activeElement === input) {
                    event.preventDefault();
                    accept();
                }
            }
            function accept() {
                if (options.mode === 'prompt') {
                    var value = input.value;
                    var min = options.minLength || 0;
                    if (min && value.trim().length < min) {
                        hint.style.display = 'block';
                        hint.textContent = 'Нужно минимум ' + min + ' символов';
                        return;
                    }
                    finish(value);
                    return;
                }
                finish(true);
            }
            heading.textContent = options.title || 'Подтверждение';
            text.textContent = options.message || '';
            icon.className = 'bi ' + (options.danger ? 'bi-exclamation-triangle' : 'bi-info-circle');
            ok.textContent = options.okText || 'Подтвердить';
            ok.className = 'btn ' + (options.danger ? 'btn-danger' : 'btn-primary');
            hint.style.display = 'none';
            if (options.mode === 'prompt') {
                input.style.display = 'block';
                input.value = options.value || '';
                input.placeholder = options.placeholder || '';
            } else {
                input.style.display = 'none';
            }
            ok.onclick = accept;
            modal.querySelectorAll('[data-crm-cancel]').forEach(function (btn) {
                btn.onclick = function () { finish(options.mode === 'prompt' ? null : false); };
            });
            modal.onclick = function (event) {
                if (event.target === modal) finish(options.mode === 'prompt' ? null : false);
            };
            document.addEventListener('keydown', onKey);
            modal.classList.add('active');
            if (options.mode === 'prompt') input.focus();
            else ok.focus();
        });
    }

    // ============================================
    // МЕНЮ ПОЛЬЗОВАТЕЛЯ
    // ============================================
    window.toggleUserMenu = function() {
        var menu = document.getElementById('userMenu');
        var arrow = document.getElementById('userMenuArrow');
        if (!menu) return;

        document.querySelectorAll('.user-popover.open').forEach(function(el) {
            if (el !== menu) {
                el.classList.remove('open');
                el.style.display = 'none';
            }
        });

        if (menu.classList.contains('open')) {
            menu.classList.remove('open');
            menu.style.display = 'none';
            if (arrow) arrow.style.transform = 'rotate(0deg)';
            if (!document.body.classList.contains('menu-open')) {
                document.body.style.overflow = '';
            }
        } else {
            menu.style.display = 'flex';
            menu.classList.add('open');
            if (arrow) arrow.style.transform = 'rotate(180deg)';
        }
    };

    document.addEventListener('click', function(e) {
        var menu = document.getElementById('userMenu');
        var userbox = document.querySelector('.userbox');
        if (menu && userbox && menu.classList.contains('open') && !userbox.contains(e.target)) {
            menu.classList.remove('open');
            menu.style.display = 'none';
            var arrow = document.getElementById('userMenuArrow');
            if (arrow) arrow.style.transform = 'rotate(0deg)';
            if (!document.body.classList.contains('menu-open')) {
                document.body.style.overflow = '';
            }
        }
    });

    document.addEventListener('keydown', function(e) {
        if (e.key === 'Escape') {
            var menu = document.getElementById('userMenu');
            if (menu && menu.classList.contains('open')) {
                menu.classList.remove('open');
                menu.style.display = 'none';
                var arrow = document.getElementById('userMenuArrow');
                if (arrow) arrow.style.transform = 'rotate(0deg)';
                if (!document.body.classList.contains('menu-open')) {
                    document.body.style.overflow = '';
                }
            }
        }
    });

    // ============================================
    // ПОДДЕРЖКА
    // ============================================
    window.toggleSupportModal = function() {
        var modal = document.getElementById('supportModal');
        if (!modal) return;

        if (modal.classList.contains('active')) {
            modal.classList.remove('active');
        } else {
            modal.classList.add('active');
            window.loadSupportContent();
        }
    };

    window.closeSupportModal = function() {
        var modal = document.getElementById('supportModal');
        if (modal) modal.classList.remove('active');
    };

    window.loadSupportContent = function() {
        var container = document.getElementById('supportContent');
        if (!container) return;

        container.innerHTML =
            '<div style="margin-bottom:12px;">' +
                '<p style="color:var(--text-muted); font-size:14px;">Выберите проблему, и мы поможем вам её решить.</p>' +
            '</div>' +
            '<div style="display:flex; flex-direction:column; gap:8px;">' +
                '<button onclick="window.supportSelect(\'password\')" class="support-option">' +
                    '<i class="bi bi-key-fill" style="color:var(--warning);"></i> Забыли пароль' +
                '</button>' +
                '<button onclick="window.supportSelect(\'access\')" class="support-option">' +
                    '<i class="bi bi-lock-fill" style="color:var(--danger);"></i> Проблемы с доступом' +
                '</button>' +
                '<button onclick="window.supportSelect(\'faq\')" class="support-option">' +
                    '<i class="bi bi-question-circle" style="color:var(--info-dark);"></i> Часто задаваемые вопросы' +
                '</button>' +
                '<button onclick="window.supportSelect(\'other\')" class="support-option">' +
                    '<i class="bi bi-chat-dots-fill" style="color:var(--primary);"></i> Другая проблема' +
                '</button>' +
            '</div>';
    };

    window.supportSelect = function(type) {
        var container = document.getElementById('supportContent');
        if (!container) return;

        var backBtn = '<div style="margin-bottom:12px;">' +
            '<button onclick="window.loadSupportContent()" class="support-back">' +
                '<i class="bi bi-arrow-left"></i> Назад' +
            '</button>' +
        '</div>';

        if (type === 'password') {
            container.innerHTML = backBtn +
                '<h4 class="support-title"><i class="bi bi-key-fill" style="color:var(--warning);"></i> Сброс пароля</h4>' +
                '<p class="support-desc">Укажите ваш ID или email, чтобы мы могли отправить запрос на сброс вашему менеджеру.</p>' +
                '<div class="form-group">' +
                    '<label for="resetEmail">ID или Email</label>' +
                    '<input type="text" id="resetEmail" class="form-control" placeholder="ST001 или email@example.com" required>' +
                '</div>' +
                '<button type="button" onclick="window.submitSupport(\'password\', document.getElementById(\'resetEmail\').value)" class="btn btn-primary" style="width:100%; margin-top:8px;">' +
                    '<i class="bi bi-send-fill"></i> Отправить запрос' +
                '</button>';
        } else if (type === 'access') {
            container.innerHTML = backBtn +
                '<h4 class="support-title"><i class="bi bi-lock-fill" style="color:var(--danger);"></i> Проблемы с доступом</h4>' +
                '<p class="support-desc">Опишите проблему, с которой вы столкнулись при входе.</p>' +
                '<div class="form-group">' +
                    '<label for="accessDescription">Описание проблемы</label>' +
                    '<textarea id="accessDescription" class="form-control" rows="3" placeholder="Например: не могу войти, пишет ошибка..." required></textarea>' +
                '</div>' +
                '<button type="button" onclick="window.submitSupport(\'access\', null, document.getElementById(\'accessDescription\').value)" class="btn btn-primary" style="width:100%; margin-top:8px;">' +
                    '<i class="bi bi-send-fill"></i> Отправить' +
                '</button>';
        } else if (type === 'faq') {
            container.innerHTML = backBtn +
                '<h4 class="support-title"><i class="bi bi-question-circle" style="color:var(--info-dark);"></i> Часто задаваемые вопросы</h4>' +
                '<div class="support-faq">' +
                    '<div class="support-faq-item">' +
                        '<strong>Как изменить свой пароль?</strong>' +
                        '<p>Пароль можно изменить в настройках профиля. Если вы забыли пароль, используйте форму сброса.</p>' +
                    '</div>' +
                    '<div class="support-faq-item">' +
                        '<strong>Как связаться с менеджером?</strong>' +
                        '<p>Отправьте запрос через раздел «Запросы» в профиле или через форму поддержки.</p>' +
                    '</div>' +
                    '<div class="support-faq-item">' +
                        '<strong>Что делать, если не получается войти?</strong>' +
                        '<p>Проверьте правильность ввода email и пароля. Если проблема сохраняется — обратитесь в поддержку.</p>' +
                    '</div>' +
                '</div>';
        } else if (type === 'other') {
            container.innerHTML = backBtn +
                '<h4 class="support-title"><i class="bi bi-chat-dots-fill" style="color:var(--primary);"></i> Другая проблема</h4>' +
                '<p class="support-desc">Опишите вашу проблему, и мы постараемся помочь.</p>' +
                '<div class="form-group">' +
                    '<label for="otherDescription">Описание</label>' +
                    '<textarea id="otherDescription" class="form-control" rows="3" placeholder="Опишите вашу проблему..." required></textarea>' +
                '</div>' +
                '<button type="button" onclick="window.submitSupport(\'other\', null, document.getElementById(\'otherDescription\').value)" class="btn btn-primary" style="width:100%; margin-top:8px;">' +
                    '<i class="bi bi-send-fill"></i> Отправить' +
                '</button>';
        }
    };

    window.submitSupport = function(category, email_or_id, description) {
        var data = {
            category: category,
            email_or_id: email_or_id || '',
            description: description || ''
        };

        fetch('/api/support/submit', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCsrfToken()
            },
            credentials: 'same-origin',
            body: JSON.stringify(data)
        })
            .then(function(response) { return response.json(); })
            .then(function(result) {
                if (result.success) {
                    if (window.showToast) window.showToast(result.message, 'success');
                    window.closeSupportModal();
                } else {
                    if (window.showToast) window.showToast(result.error || 'Ошибка отправки', 'danger');
                }
            })
            .catch(function(error) {
                console.error('Ошибка отправки:', error);
                if (window.showToast) window.showToast('Произошла ошибка при отправке', 'danger');
            });
    };

    // ============================================
    // ГЛОБАЛЬНЫЕ ОБРАБОТЧИКИ МОДАЛОК
    // ============================================
    document.addEventListener('click', function(e) {
        // Закрытие модалки по клику на фон
        if (e.target.classList && e.target.classList.contains('modal-overlay')) {
            if (e.target.classList.contains('pkm-modal-overlay')) return; // PKM обрабатывается отдельно
            e.target.classList.remove('active');
        }
    });

    document.addEventListener('keydown', function(e) {
        if (e.key === 'Escape') {
            document.querySelectorAll('.modal-overlay.active').forEach(function(m) {
                if (!m.classList.contains('pkm-modal-overlay')) {
                    m.classList.remove('active');
                }
            });
        }
    });

    // ============================================
    // АНИМАЦИЯ SPINNER
    // ============================================
    if (!document.getElementById('__spin_keyframes')) {
        var style = document.createElement('style');
        style.id = '__spin_keyframes';
        style.textContent = '@keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }';
        document.head.appendChild(style);
    }

    // ============================================
    // ЗАПУСК
    // ============================================
    document.addEventListener('DOMContentLoaded', function() {
        window.updateBadge();
        setInterval(window.updateBadge, 30000);
    });

    console.log('✅ main.js загружен');
})();