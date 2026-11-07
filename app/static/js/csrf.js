(function() {
    'use strict';
    
    function getCsrfToken() {
        const meta = document.querySelector('meta[name="csrf-token"]');
        return meta ? meta.content : '';
    }

    window.getCsrfToken = getCsrfToken;

    // ============================================
    // ДОБАВЛЕНИЕ В ФОРМЫ
    // ============================================
    function addCsrfToForm(form) {
        // Уже есть поле — не дублируем
        if (form.querySelector('input[name="csrf_token"]')) {
            return;
        }

        const token = getCsrfToken();
        if (!token) {
            console.warn('⚠️ CSRF: meta[name="csrf-token"] не найден');
            return;
        }

        const input = document.createElement('input');
        input.type = 'hidden';
        input.name = 'csrf_token';
        input.value = token;
        input.className = 'csrf-token-field';

        form.prepend(input);
    }

    function initCsrfForms() {
        const forms = document.querySelectorAll('form');
        if (forms.length === 0) return;

        const token = getCsrfToken();
        if (!token) {
            console.warn('⚠️ CSRF: meta[name="csrf-token"] не найден');
            return;
        }

        forms.forEach(function(form) {
            addCsrfToForm(form);
        });

        console.log(`🔒 CSRF: обработано ${forms.length} форм`);
    }

    // ============================================
    // ПЕРЕХВАТ FETCH
    // ============================================
    const originalFetch = window.fetch;

    window.fetch = function(url, options) {
        options = options || {};
        options.headers = options.headers || {};

        const method = (options.method || 'GET').toUpperCase();

        if (method !== 'GET' && method !== 'HEAD' && method !== 'OPTIONS') {
            const token = getCsrfToken();

            if (token) {
                // 1) Заголовок (для api_csrf_required / api_protected)
                if (!options.headers['X-CSRFToken']) {
                    options.headers['X-CSRFToken'] = token;
                }

                // 2) JSON-тело: подмешиваем csrf_token внутрь
                if (options.body && typeof options.body === 'string') {
                    try {
                        const body = JSON.parse(options.body);
                        if (
                            body &&
                            typeof body === 'object' &&
                            !Array.isArray(body) &&
                            !body.csrf_token
                        ) {
                            body.csrf_token = token;
                            options.body = JSON.stringify(body);
                        }
                    } catch (e) {
                        // Не JSON — игнорируем
                    }
                }

                // 3) FormData / URLSearchParams — csrf_token уже внутри,
                //    либо его возьмут из заголовка
            } else {
                console.warn('⚠️ CSRF: токен не найден для fetch-запроса');
            }
        }

        return originalFetch.call(this, url, options);
    };

    // ============================================
    // ПЕРЕХВАТ XHR
    // ============================================
    const originalOpen = XMLHttpRequest.prototype.open;
    const originalSetRequestHeader = XMLHttpRequest.prototype.setRequestHeader;

    XMLHttpRequest.prototype.open = function(method, url, async, user, password) {
        this._method = method;
        this._url = url;
        this._csrfAdded = false;
        return originalOpen.call(this, method, url, async !== false, user, password);
    };

    XMLHttpRequest.prototype.setRequestHeader = function(name, value) {
        const method = (this._method || 'GET').toUpperCase();

        // Добавляем CSRF один раз для небезопасных методов
        if (
            method !== 'GET' &&
            method !== 'HEAD' &&
            method !== 'OPTIONS' &&
            !this._csrfAdded &&
            name.toLowerCase() !== 'x-csrftoken'
        ) {
            const token = getCsrfToken();
            if (token) {
                originalSetRequestHeader.call(this, 'X-CSRFToken', token);
                this._csrfAdded = true;
            }
        }

        return originalSetRequestHeader.call(this, name, value);
    };

    // ============================================
    // НАБЛЮДЕНИЕ ЗА НОВЫМИ ФОРМАМИ
    // ============================================
    const observer = new MutationObserver(function(mutations) {
        let hasNewForms = false;

        mutations.forEach(function(mutation) {
            mutation.addedNodes.forEach(function(node) {
                if (node.nodeType === 1) {
                    if (node.tagName === 'FORM') {
                        hasNewForms = true;
                    }
                    if (node.querySelectorAll) {
                        if (node.querySelectorAll('form').length > 0) {
                            hasNewForms = true;
                        }
                    }
                }
            });
        });

        if (hasNewForms) {
            setTimeout(initCsrfForms, 100);
        }
    });

    // ============================================
    // ИНИЦИАЛИЗАЦИЯ
    // ============================================
    function initCsrf() {
        initCsrfForms();

        if (document.body) {
            observer.observe(document.body, {
                childList: true,
                subtree: true
            });
        }

        console.log('🔒 CSRF: защита инициализирована');
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initCsrf);
    } else {
        initCsrf();
    }

    // Turbo / HTMX
    if (typeof Turbo !== 'undefined') {
        document.addEventListener('turbo:render', initCsrfForms);
    }
    if (typeof htmx !== 'undefined') {
        document.addEventListener('htmx:afterSwap', initCsrfForms);
    }

    // Экспорт для отладки
    window.CSRF = {
        getToken: getCsrfToken,
        initForms: initCsrfForms,
        refresh: initCsrf
    };

    console.log('🔒 CSRF: скрипт загружен');
})();