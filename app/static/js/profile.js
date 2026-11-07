// ============================================
// PROFILE.JS — ЕДИНАЯ ЛОГИКА ПРОФИЛЯ
// Вкладки: Профиль, Настройки, Запросы, Уведомления
// Интеграции: Telegram, MAX, Часовой пояс, Аватар
// ============================================

(function () {
    'use strict';

    // ============================================
    // КОНСТАНТЫ И СОСТОЯНИЕ
    // ============================================
    const AVATAR_BASE_URL = '/static/images/avatar/ava_';
    const AVATAR_COUNT = 6; // ← синхронизировано с бэкендом
    const BODY_ROLE = (document.querySelector('body') || {}).dataset?.role || '';
    const IS_STUDENT = BODY_ROLE === 'STUDENT';

    const ProfileCache = {
        profile: null,
        settings: null,
        requests: null,
        notifications: null,
        loaded: { profile: false, settings: false, requests: false, notifications: false },
        currentNotifFilter: 'unread'
    };

    let selectedAvatar = null;

    // ============================================
    // CSRF — используем глобальный, если есть
    // ============================================
    function getCsrfToken() {
        if (typeof window.getCsrfToken === 'function') {
            return window.getCsrfToken();
        }
        const meta = document.querySelector('meta[name="csrf-token"]');
        if (meta && meta.getAttribute('content')) return meta.getAttribute('content');
        const input = document.querySelector('input[name="csrf_token"]');
        return input ? input.value : '';
    }

    // ============================================
    // ХЕЛПЕРЫ
    // ============================================
    function spinner(text) {
        return '<div style="text-align:center;padding:40px;color:var(--text-muted);">' +
            '<i class="bi bi-arrow-repeat" style="font-size:32px;display:block;margin-bottom:8px;animation:spin 1s linear infinite;"></i>' +
            '<span>' + (text || 'Загрузка...') + '</span></div>';
    }

    function emptyState(icon, text) {
        return '<div style="text-align:center;padding:60px 20px;color:var(--text-muted);">' +
            '<i class="bi ' + icon + '" style="font-size:48px;display:block;margin-bottom:12px;color:var(--text-light);"></i>' +
            '<span style="font-size:16px;">' + text + '</span></div>';
    }

    function isTabActive(tab) {
        const btn = document.querySelector('.profile-tab.active');
        return btn && btn.dataset.tab === tab;
    }

    function formatNotifTime(iso) {
        const d = (window.parseUtc ? window.parseUtc(iso) : new Date(iso));
        if (!d) return '';
        const now = new Date(), diff = Math.floor((now - d) / 1000);
        if (diff < 60) return 'только что';
        if (diff < 3600) return Math.floor(diff / 60) + ' мин назад';
        if (diff < 86400) return Math.floor(diff / 3600) + ' ч назад';
        if (diff < 172800) return 'вчера';
        if (diff < 604800) return Math.floor(diff / 86400) + ' дн назад';
        try {
            return new Intl.DateTimeFormat('ru-RU', {
                timeZone: window.USER_TIMEZONE || 'Europe/Moscow',
                day: 'numeric',
                month: 'short'
            }).format(d);
        } catch (e) {
            return d.toLocaleDateString('ru-RU', { day: 'numeric', month: 'short' });
        }
    }

    function escapeHtml(str) {
        if (str === null || str === undefined) return '';
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function showToast(msg, type) {
        type = type || 'success';
        const old = document.querySelector('.pkm-toast');
        if (old) old.remove();

        const toast = document.createElement('div');
        toast.className = 'pkm-toast';
        const iconMap = {
            success: 'bi-check-circle-fill',
            error: 'bi-x-circle-fill',
            warning: 'bi-exclamation-triangle-fill',
            info: 'bi-info-circle-fill'
        };
        const icon = iconMap[type] || iconMap.info;
        toast.innerHTML = '<i class="bi ' + icon + ' ' + type + '"></i> ' + escapeHtml(msg);
        document.body.appendChild(toast);

        setTimeout(function () {
            toast.style.opacity = '0';
            toast.style.transition = 'opacity 0.3s';
            setTimeout(function () { toast.remove(); }, 300);
        }, 3000);
    }

    // ============================================
    // ЕДИНАЯ ФУНКЦИЯ ОБНОВЛЕНИЯ АВАТАРА В DOM
    // ============================================
    function applyAvatarToDOM(avatarId) {
        const url = AVATAR_BASE_URL + avatarId + '.png';

        const profileImg = document.getElementById('profileAvatar');
        if (profileImg) {
            profileImg.onerror = null;
            profileImg.src = url;
        }

        const sidebarImg = document.querySelector('#userAvatar img') ||
                           document.querySelector('.ava img');
        if (sidebarImg) {
            sidebarImg.onerror = null;
            sidebarImg.src = url;
        }
    }

    // ============================================
    // SWITCH ВКЛАДОК
    // ============================================
    window.switchProfileTab = function (tab) {
        document.querySelectorAll('.profile-tab').forEach(function (btn) {
            btn.classList.toggle('active', btn.dataset.tab === tab);
        });

        try {
            const url = new URL(window.location.href);
            url.searchParams.set('tab', tab);
            window.history.replaceState({}, '', url);
        } catch (e) { /* ignore */ }

        const content = document.getElementById('profileContent');
        if (!content) return;

        if (tab === 'notifications') {
            if (!ProfileCache.loaded.notifications) {
                loadNotificationsApi(ProfileCache.currentNotifFilter);
            }
            renderNotificationsView();
            refreshNotificationsBadge();
            return;
        }
        if (tab === 'profile') { renderProfileView(); return; }
        if (tab === 'settings') { renderSettingsView(); return; }
        if (tab === 'requests') {
            if (!ProfileCache.loaded.requests) loadRequestsApi();
            renderRequestsView();
            return;
        }

        content.innerHTML = '<p class="text-muted text-center py-4">Раздел не найден</p>';
    };

    // ============================================
    // ПРОФИЛЬ
    // ============================================
    function loadProfileApi() {
        return fetch('/api/profile/', { credentials: 'same-origin' })
            .then(function (r) { return r.json(); })
            .then(function (u) {
                ProfileCache.profile = u;
                ProfileCache.loaded.profile = true;

                // Синхронизируем аватар с сервером при загрузке
                const avatarId = u.avatar || 1;
                applyAvatarToDOM(avatarId);

                if (isTabActive('profile')) renderProfileView();
            })
            .catch(function (e) { console.error('profile:', e); });
    }

    function renderProfileView() {
        const content = document.getElementById('profileContent');
        if (!content) return;

        if (!ProfileCache.loaded.profile) {
            content.innerHTML = spinner('Загрузка профиля...');
            loadProfileApi();
            return;
        }

        const u = ProfileCache.profile || {};

        content.innerHTML =
            '<div class="profile-grid">' +
                '<div class="profile-section">' +
                    '<div class="profile-section-title"><i class="bi bi-person-fill"></i> Личная информация</div>' +
                    '<div class="profile-row"><span class="label"><i class="bi bi-person"></i> ФИО</span><span class="value">' + escapeHtml(u.full_name || '—') + '</span></div>' +
                    '<div class="profile-row"><span class="label"><i class="bi bi-envelope"></i> Email</span><span class="value">' + escapeHtml(u.email || '—') + '</span></div>' +
                    '<div class="profile-row"><span class="label"><i class="bi bi-tag"></i> ID</span><span class="value">' + escapeHtml(u.display_id || u.id || '—') + '</span></div>' +
                    '<div class="profile-row"><span class="label"><i class="bi bi-person-badge"></i> Роль</span><span class="value">' + escapeHtml(u.role_name_ru || u.role || '—') + '</span></div>' +
                    '<div class="profile-row"><span class="label"><i class="bi bi-globe"></i> Часовой пояс</span><span class="value">' + escapeHtml(u.timezone || 'Europe/Moscow') + '</span></div>' +
                '</div>' +
                '<div class="profile-section">' +
                    '<div class="profile-section-title"><i class="bi bi-telephone"></i> Контакты</div>' +
                    '<div class="profile-row"><span class="label"><i class="bi bi-phone"></i> Телефон</span><span class="value">' + (u.phone ? escapeHtml(u.phone) : '<span class="empty">Не указан</span>') + '</span></div>' +
                    (u.telegram ? '<div class="profile-row"><span class="label"><i class="bi bi-telegram"></i> Telegram</span><span class="value">' + escapeHtml(u.telegram) + '</span></div>' : '') +
                    (u.grade ? '<div class="profile-row"><span class="label"><i class="bi bi-book"></i> Класс</span><span class="value">' + escapeHtml(u.grade) + '</span></div>' : '') +
                    (u.parent_name ? '<div class="profile-row"><span class="label"><i class="bi bi-person-lines-fill"></i> Родитель</span><span class="value">' + escapeHtml(u.parent_name) + '</span></div>' : '') +
                    (u.parent_phone ? '<div class="profile-row"><span class="label"><i class="bi bi-phone"></i> Тел. родителя</span><span class="value">' + escapeHtml(u.parent_phone) + '</span></div>' : '') +
                    (u.parent_messenger ? '<div class="profile-row"><span class="label"><i class="bi bi-chat"></i> Messenger родителя</span><span class="value">' + escapeHtml(u.parent_messenger) + '</span></div>' : '') +
                '</div>' +
            '</div>';
    }

    // ============================================
    // НАСТРОЙКИ
    // ============================================
    function loadSettingsApi() {
        const tasks = [
            fetch('/api/profile/', { credentials: 'same-origin' })
                .then(function (r) { return r.json(); })
                .then(function (u) {
                    ProfileCache.settings = ProfileCache.settings || {};
                    ProfileCache.settings.timezone = u.timezone || 'Europe/Moscow';
                    ProfileCache.settings.profile = u;
                }),
            fetch('/api/telegram/status', { credentials: 'same-origin' })
                .then(function (r) { return r.json(); })
                .then(function (t) {
                    ProfileCache.settings = ProfileCache.settings || {};
                    ProfileCache.settings.telegram = t;
                }),
            fetch('/api/max/status', { credentials: 'same-origin' })
                .then(function (r) { return r.json(); })
                .then(function (m) {
                    ProfileCache.settings = ProfileCache.settings || {};
                    ProfileCache.settings.max = m;
                })
        ];

        return Promise.all(tasks).then(function () {
            ProfileCache.loaded.settings = true;
            if (isTabActive('settings')) renderSettingsView();
        }).catch(function (e) { console.error('settings:', e); });
    }

    function renderSettingsView() {
        const content = document.getElementById('profileContent');
        if (!content) return;

        if (!ProfileCache.loaded.settings) {
            content.innerHTML = spinner('Загрузка настроек...');
            loadSettingsApi();
            return;
        }

        const s = ProfileCache.settings || {};
        const t = s.telegram || {};
        const m = s.max || {};

        content.innerHTML =
            '<form id="settingsForm" class="settings-form" onsubmit="return false;">' +
                '<div class="profile-grid">' +
                    '<div class="profile-section">' +
                        '<div class="profile-section-title"><i class="bi bi-gear-fill"></i> Настройки</div>' +
                        renderTelegramCard(t) +
                        renderMaxCard(m) +
                        '<div class="form-group" style="margin-top:16px;">' +
                            '<label><i class="bi bi-globe"></i> Часовой пояс</label>' +
                            '<div style="display:flex;gap:8px;align-items:center;">' +
                                '<input type="text" id="settingsTimezoneDisplay" class="form-control" value="' + escapeHtml(s.timezone || 'Europe/Moscow') + '" readonly style="flex:1;background:var(--gray-50);cursor:default;">' +
                                '<button type="button" onclick="window.openTimezoneModal()" class="btn btn-secondary btn-sm" style="white-space:nowrap;">' +
                                    '<i class="bi bi-clock-history"></i> Изменить' +
                                '</button>' +
                            '</div>' +
                            '<div class="form-help">Нажмите «Изменить» чтобы выбрать часовой пояс</div>' +
                        '</div>' +
                        '<div style="margin-top:16px;">' +
                            '<button type="button" onclick="window.saveSettings()" class="btn btn-primary" style="width:100%;">' +
                                '<i class="bi bi-check-circle-fill"></i> Сохранить настройки' +
                            '</button>' +
                        '</div>' +
                    '</div>' +
                    (IS_STUDENT ? renderStudentChangeSection() : renderInfoSection(s.profile || {})) +
                '</div>' +
            '</form>';
    }

    function renderTelegramCard(t) {
        const isBound = !!t.is_bound;
        const notificationsEnabled = t.notifications_enabled !== false;
        const username = t.telegram_username || '';

        let inner;
        if (isBound) {
            inner =
                '<div class="telegram-connected">' +
                    '<div class="telegram-user-info">' +
                        '<div class="telegram-avatar-circle"><i class="bi bi-person-fill"></i></div>' +
                        '<div class="telegram-user-details">' +
                            '<div class="telegram-username-display">' + (username ? '@' + escapeHtml(username) : 'Аккаунт привязан') + '</div>' +
                            '<div class="telegram-user-id">ID: ' + escapeHtml(t.telegram_id || '—') + '</div>' +
                            '<div class="telegram-notif-status">Уведомления: ' + (notificationsEnabled ? '✅ Включены' : '❌ Отключены') + '</div>' +
                        '</div>' +
                    '</div>' +
                    '<div class="telegram-actions">' +
                        '<button type="button" onclick="window.toggleTelegramNotifications()" class="btn btn-sm ' + (notificationsEnabled ? 'btn-secondary' : 'btn-primary') + '" style="font-size:12px;padding:4px 14px;">' +
                            '<i class="bi ' + (notificationsEnabled ? 'bi-bell-slash' : 'bi-bell') + '"></i> ' +
                            (notificationsEnabled ? 'Отключить' : 'Включить') +
                        '</button>' +
                        '<button type="button" onclick="window.sendTestNotification()" class="btn btn-sm btn-outline-primary" style="font-size:12px;padding:4px 14px;">' +
                            '<i class="bi bi-send"></i> Тест' +
                        '</button>' +
                        '<button type="button" onclick="window.unbindTelegram()" class="btn btn-sm btn-danger" style="font-size:12px;padding:4px 14px;">' +
                            '<i class="bi bi-unlink"></i> Отвязать' +
                        '</button>' +
                    '</div>' +
                '</div>';
        } else {
            inner =
                '<div class="telegram-disconnected">' +
                    '<div class="telegram-empty-state">' +
                        '<i class="bi bi-telegram telegram-empty-icon"></i>' +
                        '<p>Telegram аккаунт не привязан</p>' +
                        '<span class="telegram-empty-hint">Нажмите кнопку ниже, чтобы подключить</span>' +
                    '</div>' +
                    '<div class="telegram-actions">' +
                        '<button type="button" onclick="window.connectTelegram()" class="btn btn-primary" style="width:100%;padding:10px;">' +
                            '<i class="bi bi-plug"></i> Подключить Telegram' +
                        '</button>' +
                    '</div>' +
                '</div>';
        }

        return '<div class="form-group telegram-bind-section">' +
            '<label style="display:flex;align-items:center;gap:6px;margin-bottom:8px;">' +
                '<i class="bi bi-telegram" style="color:var(--primary);font-size:18px;"></i>' +
                '<span style="font-weight:600;font-size:14px;">Telegram</span>' +
                '<span class="telegram-status ' + (isBound ? 'connected' : 'disconnected') + '">' +
                    (isBound ? '✅ Подключен' : '❌ Не подключен') +
                '</span>' +
            '</label>' +
            inner +
        '</div>';
    }

    function renderMaxCard(m) {
        const isBound = !!m.is_bound;
        const notificationsEnabled = m.notifications_enabled !== false;
        const username = m.max_username || '';

        let inner;
        if (isBound) {
            inner =
                '<div class="telegram-connected">' +
                    '<div class="telegram-user-info">' +
                        '<div class="telegram-avatar-circle"><i class="bi bi-person-fill"></i></div>' +
                        '<div class="telegram-user-details">' +
                            '<div class="telegram-username-display">' + (username ? '@' + escapeHtml(username) : 'Аккаунт привязан') + '</div>' +
                            '<div class="telegram-user-id">ID: ' + escapeHtml(m.max_user_id || '—') + '</div>' +
                            '<div class="telegram-notif-status">Уведомления: ' + (notificationsEnabled ? '✅ Включены' : '❌ Отключены') + '</div>' +
                        '</div>' +
                    '</div>' +
                    '<div class="telegram-actions">' +
                        '<button type="button" onclick="window.toggleMaxNotifications()" class="btn btn-sm ' + (notificationsEnabled ? 'btn-secondary' : 'btn-primary') + '" style="font-size:12px;padding:4px 14px;">' +
                            '<i class="bi ' + (notificationsEnabled ? 'bi-bell-slash' : 'bi-bell') + '"></i> ' +
                            (notificationsEnabled ? 'Отключить' : 'Включить') +
                        '</button>' +
                        '<button type="button" onclick="window.sendTestMaxNotification()" class="btn btn-sm btn-outline-primary" style="font-size:12px;padding:4px 14px;">' +
                            '<i class="bi bi-send"></i> Тест' +
                        '</button>' +
                        '<button type="button" onclick="window.unbindMax()" class="btn btn-sm btn-danger" style="font-size:12px;padding:4px 14px;">' +
                            '<i class="bi bi-unlink"></i> Отвязать' +
                        '</button>' +
                    '</div>' +
                '</div>';
        } else {
            inner =
                '<div class="telegram-disconnected">' +
                    '<div class="telegram-empty-state">' +
                        '<i class="bi bi-chat-dots-fill telegram-empty-icon"></i>' +
                        '<p>MAX аккаунт не привязан</p>' +
                        '<span class="telegram-empty-hint">Нажмите кнопку ниже, чтобы подключить</span>' +
                    '</div>' +
                    '<div class="telegram-actions">' +
                        '<button type="button" onclick="window.connectMax()" class="btn btn-primary" style="width:100%;padding:10px;">' +
                            '<i class="bi bi-plug"></i> Подключить MAX' +
                        '</button>' +
                    '</div>' +
                '</div>';
        }

        return '<div class="form-group max-bind-section" style="margin-top:16px;">' +
            '<label style="display:flex;align-items:center;gap:6px;margin-bottom:8px;">' +
                '<i class="bi bi-chat-dots-fill" style="color:var(--primary);font-size:18px;"></i>' +
                '<span style="font-weight:600;font-size:14px;">MAX</span>' +
                '<span class="telegram-status ' + (isBound ? 'connected' : 'disconnected') + '">' +
                    (isBound ? '✅ Подключен' : '❌ Не подключен') +
                '</span>' +
            '</label>' +
            inner +
        '</div>';
    }

    function renderStudentChangeSection() {
        return '<div class="profile-section">' +
            '<div class="profile-section-title"><i class="bi bi-pencil-square"></i> Запрос на изменение</div>' +
            '<p style="color:var(--text-muted);font-size:13px;margin-bottom:12px;">' +
                'Отправьте запрос менеджеру на изменение <strong>телефона, класса, ФИО или данных родителей</strong>.' +
            '</p>' +
            '<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:10px;">' +
                '<div class="form-group">' +
                    '<label>Поле</label>' +
                    '<select id="changeField" class="form-control">' +
                        '<option value="phone">Телефон</option>' +
                        '<option value="grade">Класс</option>' +
                        '<option value="full_name">ФИО</option>' +
                        '<option value="parent_name">Имя родителя</option>' +
                        '<option value="parent_phone">Телефон родителя</option>' +
                        '<option value="parent_messenger">Messenger родителя</option>' +
                    '</select>' +
                '</div>' +
                '<div class="form-group">' +
                    '<label>Новое значение</label>' +
                    '<input type="text" id="changeValue" class="form-control" placeholder="Введите значение">' +
                '</div>' +
            '</div>' +
            '<div class="form-group">' +
                '<label>Причина (необязательно, минимум 10 символов)</label>' +
                '<textarea id="changeReason" class="form-control" rows="2" placeholder="Почему нужно изменить?"></textarea>' +
            '</div>' +
            '<button type="button" onclick="window.submitChangeRequest()" class="btn btn-secondary" style="width:100%;">' +
                '<i class="bi bi-send-fill"></i> Отправить запрос менеджеру' +
            '</button>' +
        '</div>';
    }

    function renderInfoSection(profile) {
        const role = profile.role || '';
        const text = role === 'TUTOR' ? 'Вы репетитор. Для изменения данных обратитесь к руководителю.'
            : role === 'MANAGER' ? 'Вы менеджер. Для изменения данных обратитесь к руководителю.'
            : 'Для изменения данных обратитесь к администратору.';

        return '<div class="profile-section">' +
            '<div class="profile-section-title"><i class="bi bi-info-circle"></i> Информация</div>' +
            '<p style="color:var(--text-muted);font-size:13px;line-height:1.6;">' + escapeHtml(text) + '</p>' +
        '</div>';
    }

    // ============================================
    // ЗАПРОСЫ
    // ============================================
    function loadRequestsApi() {
        if (!IS_STUDENT) {
            ProfileCache.loaded.requests = true;
            return Promise.resolve();
        }
        return fetch('/api/profile/change-requests', { credentials: 'same-origin' })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                ProfileCache.requests = data.requests || [];
                ProfileCache.loaded.requests = true;

                const pendingCount = ProfileCache.requests.filter(function (r) { return r.status === 'pending'; }).length;
                const badge = document.getElementById('requestsBadge');
                if (badge) {
                    if (pendingCount > 0) {
                        badge.textContent = pendingCount;
                        badge.style.display = 'inline-block';
                    } else {
                        badge.style.display = 'none';
                    }
                }

                if (isTabActive('requests')) renderRequestsView();
            })
            .catch(function (e) { console.error('requests:', e); });
    }

    function renderRequestsView() {
        const content = document.getElementById('profileContent');
        if (!content) return;

        if (!ProfileCache.loaded.requests) {
            content.innerHTML = spinner('Загрузка запросов...');
            loadRequestsApi();
            return;
        }

        const items = ProfileCache.requests || [];
        if (!items.length) {
            content.innerHTML = emptyState('bi-inbox', 'Запросов нет');
            return;
        }

        const statusMap = {
            pending: { label: '⏳ Ожидает', cls: 'pending' },
            approved: { label: '✅ Одобрено', cls: 'approved' },
            rejected: { label: '❌ Отклонено', cls: 'rejected' }
        };

        content.innerHTML = '<div style="padding:4px;">' + items.map(function (r) {
            const st = statusMap[r.status] || { label: r.status, cls: 'info' };
            return '<div style="background:var(--surface-card);border:1px solid var(--border-light);border-radius:10px;padding:14px 18px;margin-bottom:10px;">' +
                '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">' +
                    '<strong>' + escapeHtml(r.field_name_ru || r.field_name) + '</strong>' +
                    '<span style="font-size:12px;font-weight:600;">' + st.label + '</span>' +
                '</div>' +
                '<div style="margin-top:6px;font-size:13px;color:var(--text-secondary);">' +
                    escapeHtml(r.current_value || '—') + ' → <strong style="color:var(--primary);">' + escapeHtml(r.requested_value || '—') + '</strong>' +
                '</div>' +
                (r.reason ? '<div style="margin-top:6px;font-size:13px;color:var(--text-muted);"><i class="bi bi-chat"></i> ' + escapeHtml(r.reason) + '</div>' : '') +
                (r.review_comment ? '<div style="margin-top:6px;font-size:13px;color:var(--text-muted);"><i class="bi bi-reply"></i> ' + escapeHtml(r.review_comment) + '</div>' : '') +
            '</div>';
        }).join('') + '</div>';
    }

    // ============================================
    // УВЕДОМЛЕНИЯ
    // ============================================
    function loadNotificationsApi(filter) {
        filter = filter || 'unread';
        ProfileCache.currentNotifFilter = filter;

        return fetch('/api/notifications/?filter=' + encodeURIComponent(filter), { credentials: 'same-origin' })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                ProfileCache.notifications = data.notifications || [];
                ProfileCache.loaded.notifications = true;
                if (isTabActive('notifications')) renderNotificationsView();
                refreshNotificationsBadge();
            })
            .catch(function (e) { console.error('notifications:', e); });
    }

    function renderNotificationsView() {
        const content = document.getElementById('profileContent');
        if (!content) return;

        const header =
            '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:16px;">' +
                '<div style="display:flex;gap:8px;flex-wrap:wrap;">' +
                    '<button class="filter-chip ' + (ProfileCache.currentNotifFilter === 'unread' ? 'active' : '') + '" onclick="window.filterNotifications(\'unread\')">' +
                        '<i class="bi bi-envelope"></i> Непрочитанные' +
                        '<span class="badge" id="unreadCountBadge" style="background:var(--danger);color:#fff;padding:0 8px;border-radius:10px;font-size:11px;">0</span>' +
                    '</button>' +
                    '<button class="filter-chip ' + (ProfileCache.currentNotifFilter === 'all' ? 'active' : '') + '" onclick="window.filterNotifications(\'all\')">' +
                        '<i class="bi bi-list"></i> Все' +
                    '</button>' +
                    '<button class="filter-chip ' + (ProfileCache.currentNotifFilter === 'sticky' ? 'active' : '') + '" onclick="window.filterNotifications(\'sticky\')">' +
                        '<i class="bi bi-pin-angle"></i> Важные' +
                    '</button>' +
                '</div>' +
                '<button class="btn btn-secondary btn-sm" onclick="window.markAllNotificationsRead()">' +
                    '<i class="bi bi-check2-all"></i> Прочитать все' +
                '</button>' +
            '</div>';

        if (!ProfileCache.loaded.notifications) {
            content.innerHTML = '<div style="padding:4px;">' + header + spinner('Загрузка уведомлений...') + '</div>';
            return;
        }

        const items = ProfileCache.notifications || [];
        const unread = items.filter(function (n) { return !n.is_read; }).length;
        let listHtml;

        if (!items.length) {
            listHtml = emptyState('bi-bell-slash',
                ProfileCache.currentNotifFilter === 'unread' ? 'Все уведомления прочитаны!' : 'Уведомлений нет');
        } else {
            listHtml = items.map(function (n) {
                const typeIcon = { info: 'ℹ️', success: '✅', warning: '⚠️', danger: '❌' }[n.type] || '🔔';
                const classes = 'notif-card' + (!n.is_read ? ' unread' : '') + (n.is_sticky ? ' sticky' : '');
                return '<div class="' + classes + '">' +
                    '<div class="notif-header">' +
                        '<div class="notif-title">' + typeIcon + ' ' + escapeHtml(n.title || '') + '</div>' +
                        '<div class="notif-time">' + (n.created_at ? formatNotifTime(n.created_at) : '') + '</div>' +
                    '</div>' +
                    '<div class="notif-message">' + escapeHtml(n.message || '') + '</div>' +
                    '<div class="notif-actions">' +
                        (n.link ? '<a href="' + escapeHtml(n.link) + '" class="btn btn-primary btn-sm"><i class="bi bi-box-arrow-up-right"></i> Открыть</a>' : '') +
                        (!n.is_read ? '<button class="btn btn-secondary btn-sm" onclick="window.markNotificationRead(' + n.id + ')"><i class="bi bi-check2"></i> Прочитано</button>' : '') +
                    '</div>' +
                '</div>';
            }).join('');
        }

        content.innerHTML = '<div style="padding:4px;">' + header + '<div id="notificationsList">' + listHtml + '</div></div>';

        const badge = document.getElementById('unreadCountBadge');
        if (badge) badge.textContent = unread;
        updateNotificationsHeaderBadge(unread);
    }

    function updateNotificationsHeaderBadge(count) {
        const badge = document.getElementById('notificationsBadge');
        if (!badge) return;
        if (count > 0) {
            badge.textContent = count;
            badge.style.display = 'inline-block';
        } else {
            badge.style.display = 'none';
        }
    }

    window.filterNotifications = function (filter) {
        ProfileCache.currentNotifFilter = filter;
        ProfileCache.loaded.notifications = false;
        renderNotificationsView();
        loadNotificationsApi(filter);
    };

    window.markNotificationRead = function (id) {
        fetch('/api/notifications/' + id + '/read', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCsrfToken() },
            credentials: 'same-origin',
            body: '{}'
        })
            .then(function (r) { return r.json(); })
            .then(function () {
                if (ProfileCache.notifications) {
                    ProfileCache.notifications.forEach(function (n) { if (n.id === id) n.is_read = true; });
                }
                renderNotificationsView();
                refreshNotificationsBadge();
            })
            .catch(function (e) { console.error(e); });
    };

    window.markAllNotificationsRead = function () {
        fetch('/api/notifications/read-all', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCsrfToken() },
            credentials: 'same-origin',
            body: '{}'
        })
            .then(function (r) { return r.json(); })
            .then(function () {
                if (ProfileCache.notifications) {
                    ProfileCache.notifications.forEach(function (n) { n.is_read = true; });
                }
                renderNotificationsView();
                refreshNotificationsBadge();
            })
            .catch(function (e) { console.error(e); });
    };

    function refreshNotificationsBadge() {
        fetch('/api/notifications/count', { credentials: 'same-origin' })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                updateNotificationsHeaderBadge(data.count || 0);
                const unreadBadge = document.getElementById('unreadCountBadge');
                if (unreadBadge) unreadBadge.textContent = data.count || 0;
            })
            .catch(function () {});
    }

    // ============================================
    // TELEGRAM
    // ============================================
    window.connectTelegram = function () {
        showToast('⏳ Генерация ссылки для привязки...', 'info');
        fetch('/api/telegram/generate-bind-link', { credentials: 'same-origin' })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                if (data.link) {
                    showToast('📱 Открываем Telegram для привязки...', 'info');
                    window.open(data.link, '_blank');
                    pollBindStatus('/api/telegram/status', 'Telegram');
                } else {
                    showToast('❌ ' + (data.error || 'Ошибка генерации ссылки'), 'error');
                }
            })
            .catch(function () { showToast('❌ Ошибка соединения с сервером', 'error'); });
    };

    window.unbindTelegram = function () {
        window.crmConfirm('Отвязать Telegram?\n\nПосле отвязки уведомления в Telegram приходить не будут.', { danger: true, okText: 'Отвязать' }).then(function (ok) {
        if (!ok) return;
        fetch('/api/telegram/unbind', {
            method: 'POST',
            headers: { 'X-CSRFToken': getCsrfToken() },
            credentials: 'same-origin'
        })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                if (data.success) {
                    showToast('✅ Telegram аккаунт отвязан', 'success');
                    ProfileCache.loaded.settings = false;
                    loadSettingsApi();
                } else {
                    showToast('❌ ' + (data.error || 'Ошибка при отвязке'), 'error');
                }
            })
            .catch(function () { showToast('❌ Ошибка при отвязке', 'error'); });
        });
    };

    window.sendTestNotification = function () {
        showToast('⏳ Отправка тестового уведомления...', 'info');
        fetch('/api/telegram/send-test', {
            method: 'POST',
            headers: { 'X-CSRFToken': getCsrfToken() },
            credentials: 'same-origin'
        })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                if (data.success) showToast('✅ Тестовое уведомление отправлено! Проверьте Telegram.', 'success');
                else showToast('❌ ' + (data.error || 'Ошибка при отправке'), 'error');
            })
            .catch(function () { showToast('❌ Ошибка при отправке тестового уведомления', 'error'); });
    };

    window.toggleTelegramNotifications = function () {
        fetch('/api/telegram/status', { credentials: 'same-origin' })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                const newStatus = !data.notifications_enabled;

                fetch('/api/profile/settings', {
                    method: 'PUT',
                    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCsrfToken() },
                    credentials: 'same-origin',
                    body: JSON.stringify({ telegram_notifications: newStatus })
                })
                    .then(function (r) { return r.json(); })
                    .then(function (result) {
                        if (result.success) {
                            showToast(newStatus ? '✅ Уведомления включены' : '❌ Уведомления отключены', 'success');
                            ProfileCache.loaded.settings = false;
                            loadSettingsApi();
                        } else {
                            showToast('❌ ' + (result.error || 'Ошибка'), 'error');
                        }
                    });
            })
            .catch(function () { showToast('❌ Ошибка при изменении настроек', 'error'); });
    };

    // ============================================
    // MAX
    // ============================================
    window.connectMax = function () {
        showToast('⏳ Генерация ссылки для привязки...', 'info');
        fetch('/api/max/generate-bind-link', { credentials: 'same-origin' })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                if (data.link) {
                    showToast('📱 Открываем MAX для привязки...', 'info');
                    window.open(data.link, '_blank');
                    pollBindStatus('/api/max/status', 'MAX');
                } else {
                    showToast('❌ ' + (data.error || 'Ошибка генерации ссылки'), 'error');
                }
            })
            .catch(function () { showToast('❌ Ошибка соединения с сервером', 'error'); });
    };

    window.unbindMax = function () {
        window.crmConfirm('Отвязать MAX?\n\nПосле отвязки уведомления в MAX приходить не будут.', { danger: true, okText: 'Отвязать' }).then(function (ok) {
        if (!ok) return;
        fetch('/api/max/unbind', {
            method: 'POST',
            headers: { 'X-CSRFToken': getCsrfToken() },
            credentials: 'same-origin'
        })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                if (data.success) {
                    showToast('✅ MAX аккаунт отвязан', 'success');
                    ProfileCache.loaded.settings = false;
                    loadSettingsApi();
                } else {
                    showToast('❌ ' + (data.error || 'Ошибка при отвязке'), 'error');
                }
            })
            .catch(function () { showToast('❌ Ошибка при отвязке', 'error'); });
        });
    };

    window.sendTestMaxNotification = function () {
        showToast('⏳ Отправка тестового уведомления...', 'info');
        fetch('/api/max/send-test', {
            method: 'POST',
            headers: { 'X-CSRFToken': getCsrfToken() },
            credentials: 'same-origin'
        })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                if (data.success) showToast('✅ Тестовое уведомление отправлено! Проверьте MAX.', 'success');
                else showToast('❌ ' + (data.error || 'Ошибка при отправке'), 'error');
            })
            .catch(function () { showToast('❌ Ошибка при отправке тестового уведомления', 'error'); });
    };

    window.toggleMaxNotifications = function () {
        fetch('/api/max/status', { credentials: 'same-origin' })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                const newStatus = !data.notifications_enabled;

                fetch('/api/profile/settings', {
                    method: 'PUT',
                    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCsrfToken() },
                    credentials: 'same-origin',
                    body: JSON.stringify({ max_notifications: newStatus })
                })
                    .then(function (r) { return r.json(); })
                    .then(function (result) {
                        if (result.success) {
                            showToast(newStatus ? '✅ Уведомления включены' : '❌ Уведомления отключены', 'success');
                            ProfileCache.loaded.settings = false;
                            loadSettingsApi();
                        } else {
                            showToast('❌ ' + (result.error || 'Ошибка'), 'error');
                        }
                    });
            })
            .catch(function () { showToast('❌ Ошибка при изменении настроек', 'error'); });
    };

    function pollBindStatus(statusUrl, channelName) {
        let attempts = 0;
        const maxAttempts = 30;
        const interval = setInterval(function () {
            attempts++;
            fetch(statusUrl, { credentials: 'same-origin' })
                .then(function (r) { return r.json(); })
                .then(function (data) {
                    if (data.is_bound) {
                        clearInterval(interval);
                        showToast('✅ ' + channelName + ' успешно привязан!', 'success');
                        ProfileCache.loaded.settings = false;
                        loadSettingsApi();
                    } else if (attempts >= maxAttempts) {
                        clearInterval(interval);
                        showToast('⏰ Привязка ' + channelName + ' не подтверждена. Попробуйте снова.', 'warning');
                    }
                })
                .catch(function () { /* ignore */ });
        }, 3000);
    }

    // ============================================
    // СОХРАНЕНИЕ НАСТРОЕК
    // ============================================
    window.saveSettings = function () {
        const timezoneDisplay = document.getElementById('settingsTimezoneDisplay');
        const data = {};
        if (timezoneDisplay) data.timezone = timezoneDisplay.value;

        fetch('/api/profile/settings', {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCsrfToken() },
            credentials: 'same-origin',
            body: JSON.stringify(data)
        })
            .then(function (r) { return r.json(); })
            .then(function (result) {
                if (result.success) {
                    showToast(result.message || 'Настройки сохранены', 'success');
                    ProfileCache.loaded.settings = false;
                    loadSettingsApi();
                } else {
                    showToast('Ошибка: ' + (result.error || 'неизвестная'), 'error');
                }
            })
            .catch(function () { showToast('Ошибка сохранения', 'error'); });
    };

    // ============================================
    // ОТПРАВКА ЗАПРОСА (STUDENT)
    // ============================================
    window.submitChangeRequest = function () {
        const field = document.getElementById('changeField');
        const value = document.getElementById('changeValue');
        const reason = document.getElementById('changeReason');

        if (!value || !value.value.trim()) {
            showToast('Укажите новое значение', 'warning');
            return;
        }
        if (reason && reason.value.trim() && reason.value.trim().length < 10) {
            showToast('Причина должна быть не менее 10 символов', 'warning');
            return;
        }

        const data = {
            field_name: field.value,
            requested_value: value.value.trim(),
            reason: reason ? reason.value.trim() : ''
        };

        fetch('/api/profile/request-change', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCsrfToken() },
            credentials: 'same-origin',
            body: JSON.stringify(data)
        })
            .then(function (r) { return r.json(); })
            .then(function (result) {
                if (result.success) {
                    showToast(result.message || 'Запрос отправлен!', 'success');
                    value.value = '';
                    if (reason) reason.value = '';
                    ProfileCache.loaded.requests = false;
                    loadRequestsApi();
                } else {
                    showToast('Ошибка: ' + result.error, 'error');
                }
            })
            .catch(function () { showToast('Ошибка отправки запроса', 'error'); });
    };

    // ============================================
    // АВАТАР
    // ============================================
    window.openAvatarModal = function () {
        const modal = document.getElementById('avatarModal');
        if (modal) {
            modal.style.display = 'flex';
            modal.classList.add('active');
            loadAvatars();
        }
    };

    window.closeAvatarModal = function () {
        const modal = document.getElementById('avatarModal');
        if (modal) {
            modal.style.display = 'none';
            modal.classList.remove('active');
        }
        selectedAvatar = null;
    };

    function loadAvatars() {
        const grid = document.getElementById('avatarGrid');
        if (!grid) return;

        // Текущий аватар берём из ProfileCache (сервер), а не из localStorage
        const currentAvatarId =
            (ProfileCache.profile && ProfileCache.profile.avatar) ||
            (document.getElementById('profileAvatar') || {}).dataset?.avatarId ||
            1;

        selectedAvatar = currentAvatarId;

        grid.innerHTML = '';

        for (let i = 1; i <= AVATAR_COUNT; i++) {
            (function (idx) {
                const div = document.createElement('div');
                div.className = 'avatar-option';
                if (idx === currentAvatarId) {
                    div.classList.add('selected');
                }
                div.dataset.avatarId = idx;

                const img = document.createElement('img');
                img.src = AVATAR_BASE_URL + idx + '.png';
                img.alt = 'Аватар ' + idx;
                // При ошибке — не ломаем верстку, просто показываем заглушку
                img.onerror = function () {
                    this.onerror = null;
                    this.style.display = 'none';
                    const fallback = document.createElement('span');
                    fallback.textContent = idx;
                    fallback.style.cssText = 'font-size:32px;font-weight:700;color:var(--primary);';
                    div.insertBefore(fallback, div.firstChild);
                };

                div.appendChild(img);

                const check = document.createElement('div');
                check.className = 'check';
                check.innerHTML = '<i class="bi bi-check-lg"></i>';
                div.appendChild(check);

                const label = document.createElement('div');
                label.className = 'avatar-label';
                label.textContent = 'Аватар ' + idx;
                div.appendChild(label);

                div.onclick = function () {
                    document.querySelectorAll('.avatar-option').forEach(function (el) {
                        el.classList.remove('selected');
                    });
                    this.classList.add('selected');
                    selectedAvatar = idx;
                };

                grid.appendChild(div);
            })(i);
        }
    }

    window.saveAvatar = function () {
        if (!selectedAvatar) { showToast('Выберите аватар', 'warning'); return; }

        const btn = document.querySelector('#avatarModal .btn-primary');
        const originalText = btn ? btn.innerHTML : null;
        if (btn) {
            btn.disabled = true;
            btn.innerHTML = '<i class="bi bi-arrow-repeat" style="animation:spin 1s linear infinite;"></i> Сохранение...';
        }

        fetch('/api/profile/avatar', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCsrfToken() },
            credentials: 'same-origin',
            body: JSON.stringify({ avatar_id: selectedAvatar })
        })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                if (data.success) {
                    // Обновляем кэш профиля
                    if (ProfileCache.profile) {
                        ProfileCache.profile.avatar = selectedAvatar;
                    }
                    // Обновляем DOM (профиль + сайдбар)
                    applyAvatarToDOM(selectedAvatar);

                    showToast('Аватар обновлён', 'success');
                    window.closeAvatarModal();
                } else {
                    showToast('Ошибка: ' + (data.error || 'неизвестная'), 'error');
                }
            })
            .catch(function () { showToast('Ошибка сохранения', 'error'); })
            .finally(function () {
                if (btn) {
                    btn.disabled = false;
                    if (originalText) btn.innerHTML = originalText;
                }
            });
    };

    // ============================================
    // ЧАСОВОЙ ПОЯС
    // ============================================
    window.openTimezoneModal = function () {
        const modal = document.getElementById('timezoneModal');
        if (modal) {
            modal.style.display = 'flex';
            modal.classList.add('active');
            loadTimezoneOptions();
        }
    };

    window.closeTimezoneModal = function () {
        const modal = document.getElementById('timezoneModal');
        if (modal) {
            modal.style.display = 'none';
            modal.classList.remove('active');
        }
    };

    function loadTimezoneOptions() {
        const cities = [
            { name: 'Калининград', timezone: 'Europe/Kaliningrad' },
            { name: 'Москва', timezone: 'Europe/Moscow' },
            { name: 'Самара', timezone: 'Europe/Samara' },
            { name: 'Екатеринбург', timezone: 'Asia/Yekaterinburg' },
            { name: 'Омск', timezone: 'Asia/Omsk' },
            { name: 'Новосибирск', timezone: 'Asia/Novosibirsk' },
            { name: 'Красноярск', timezone: 'Asia/Krasnoyarsk' },
            { name: 'Иркутск', timezone: 'Asia/Irkutsk' },
            { name: 'Якутск', timezone: 'Asia/Yakutsk' },
            { name: 'Владивосток', timezone: 'Asia/Vladivostok' },
            { name: 'Магадан', timezone: 'Asia/Magadan' },
            { name: 'Камчатка', timezone: 'Asia/Kamchatka' }
        ];

        const container = document.getElementById('timezoneQuickSelect');
        if (!container) return;

        const curEl = document.getElementById('currentTimezoneDisplay');
        const currentTimezone = (curEl ? curEl.textContent : 'Europe/Moscow').trim();

        container.innerHTML = cities.map(function (city) {
            const isActive = city.timezone === currentTimezone;
            return '<button type="button" onclick="window.selectCityTimezone(\'' + city.timezone + '\')" ' +
                'style="padding:8px 6px;border-radius:var(--radius-sm);' +
                'border:2px solid ' + (isActive ? 'var(--primary)' : 'var(--border)') + ';' +
                'background:' + (isActive ? 'var(--primary-bg)' : 'var(--surface)') + ';' +
                'color:' + (isActive ? 'var(--primary)' : 'var(--text-secondary)') + ';' +
                'font-weight:' + (isActive ? '600' : '500') + ';font-size:13px;cursor:pointer;' +
                'transition:all 0.2s ease;font-family:var(--font-family);text-align:center;width:100%;">' +
                city.name + '</button>';
        }).join('');
    }

    window.selectCityTimezone = function (timezone) {
        const input = document.getElementById('customTimezoneInput');
        if (input) input.value = timezone;
        const form = document.getElementById('timezoneForm');
        if (form) form.submit();
    };

    window.syncWithDevice = function () {
        const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
        if (!timezone) { showToast('Не удалось определить часовой пояс', 'error'); return; }

        fetch('/profile/sync-timezone', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCsrfToken() },
            credentials: 'same-origin',
            body: JSON.stringify({ timezone: timezone })
        })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                if (data.success) {
                    showToast('✅ Часовой пояс синхронизирован с устройством', 'success');
                    const display = document.getElementById('currentTimezoneDisplay');
                    if (display) display.textContent = timezone;
                    const settingsDisplay = document.getElementById('settingsTimezoneDisplay');
                    if (settingsDisplay) settingsDisplay.value = timezone;
                    window.USER_TIMEZONE = timezone;
                    if (typeof updateClock === 'function') updateClock();
                    loadTimezoneOptions();
                    setTimeout(window.closeTimezoneModal, 1500);
                } else {
                    showToast('Ошибка: ' + data.error, 'error');
                }
            })
            .catch(function () { showToast('Ошибка синхронизации', 'error'); });
    };

    // ============================================
    // ЗАКРЫТИЕ МОДАЛОК ПО КЛИКУ ВНЕ
    // ============================================
    document.addEventListener('click', function (e) {
        const avatarModal = document.getElementById('avatarModal');
        if (avatarModal && avatarModal.style.display === 'flex' && e.target === avatarModal) {
            window.closeAvatarModal();
        }
        const timezoneModal = document.getElementById('timezoneModal');
        if (timezoneModal && timezoneModal.style.display === 'flex' && e.target === timezoneModal) {
            window.closeTimezoneModal();
        }
    });

    // ============================================
    // ПРЕДЗАГРУЗКА
    // ============================================
    function preloadAll() {
        loadProfileApi();
        loadSettingsApi();
        loadNotificationsApi('unread');
        loadRequestsApi();
        refreshNotificationsBadge();
        setInterval(refreshNotificationsBadge, 60000);
    }

    // ============================================
    // ИНИЦИАЛИЗАЦИЯ
    // ============================================
    document.addEventListener('DOMContentLoaded', function () {
        window.CURRENT_USER_ROLE = BODY_ROLE;

        // Убрали затирание аватара из localStorage.
        // Аватар теперь берётся ТОЛЬКО с сервера через loadProfileApi().
        // localStorage больше не является источником истины.

        const tab = new URLSearchParams(window.location.search).get('tab') || 'profile';

        if (tab === 'notifications') loadNotificationsApi(ProfileCache.currentNotifFilter);
        if (tab === 'requests') loadRequestsApi();

        window.switchProfileTab(tab);

        preloadAll();

        if (window.PkmMenu && typeof window.PkmMenu.init === 'function') {
            setTimeout(window.PkmMenu.init, 300);
        }
    });

})();