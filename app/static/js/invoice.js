(function () {
    'use strict';

    var state = {
        studentId: null,
        studentName: '',
        isSandbox: false,
        transactionId: null,
        paymentLink: null,
    };

    function getCsrfToken() {
        var meta = document.querySelector('meta[name="csrf-token"]');
        return meta ? meta.getAttribute('content') : '';
    }

    function showToast(msg, type) {
        if (window.showToast) {
            window.showToast(msg, type || 'info');
        } else {
            console.log('[toast]', type, msg);
        }
    }

    function formatMoney(v) {
        if (v === null || v === undefined) return '—';
        return new Intl.NumberFormat('ru-RU').format(Math.round(v)) + ' ₽';
    }

    function open(studentId, studentName) {
        state.studentId = studentId;
        state.studentName = studentName || '';
        state.transactionId = null;
        state.paymentLink = null;

        var modal = document.getElementById('createInvoiceModal');
        if (!modal) {
            console.error('createInvoiceModal not found');
            return;
        }

        // Сброс состояний
        document.getElementById('invoiceStepPreview').style.display = 'block';
        document.getElementById('invoiceStepDone').style.display = 'none';
        document.getElementById('invoiceDebtInfo').innerHTML =
            '<div style="text-align:center; padding:20px; color:var(--text-muted);">' +
                '<i class="bi bi-arrow-repeat" style="font-size:24px; animation:spin 1s linear infinite;"></i>' +
                '<p style="margin-top:8px;">Загрузка...</p>' +
            '</div>';
        document.getElementById('invoicePendingWarning').style.display = 'none';
        document.getElementById('invoiceCreateBtn').style.display = 'inline-flex';
        document.getElementById('createInvoiceSubtitle').textContent = state.studentName;

        modal.classList.add('active');

        // Загружаем долг
        loadDebt();
    }

    function close() {
        var modal = document.getElementById('createInvoiceModal');
        if (modal) modal.classList.remove('active');
    }

    function loadDebt() {
        if (!state.studentId) return;

        InvoicesAPI.getDebt(state.studentId)
            .then(function (data) {
                renderDebt(data);
            })
            .catch(function (err) {
                console.error('loadDebt error:', err);
                document.getElementById('invoiceDebtInfo').innerHTML =
                    '<div style="text-align:center; padding:20px; color:var(--danger);">' +
                        '<i class="bi bi-exclamation-triangle-fill" style="font-size:24px;"></i>' +
                        '<p style="margin-top:8px;">Не удалось загрузить задолженность</p>' +
                        '<p style="font-size:13px; color:var(--text-muted);">' + (err.message || '') + '</p>' +
                    '</div>';
                document.getElementById('invoiceCreateBtn').disabled = true;
            });
    }

    function renderDebt(data) {
        var subjects = data.subjects || [];
        state.subjects = subjects;

        if (!subjects.length) {
            document.getElementById('invoiceDebtInfo').innerHTML =
                '<div style="text-align:center; padding:20px; color:var(--success);">' +
                    '<i class="bi bi-check-circle-fill" style="font-size:32px;"></i>' +
                    '<p style="margin-top:8px; font-weight:600;">Неоплаченных часов нет</p>' +
                    '<p style="font-size:13px; color:var(--text-muted);">Можно выставить предоплату: укажите будущие часы, если они появятся в списке предметов карточки</p>' +
                '</div>';
            document.getElementById('invoiceCreateBtn').disabled = true;
            return;
        }

        document.getElementById('invoiceCreateBtn').disabled = false;
        var rows = subjects.map(function (s) {
            return '<label style="display:flex; justify-content:space-between; align-items:center; gap:12px; padding:8px 0; border-bottom:1px solid var(--border-light, #F0F1F3);">' +
                '<span style="font-weight:600;">' + s.subject + '</span>' +
                '<span style="display:flex; align-items:center; gap:6px;">' +
                    '<input type="number" min="0" step="0.5" class="form-control invoice-hours" ' +
                        'data-subject-id="' + s.student_subject_id + '" value="' + s.hours + '" style="width:90px;">' +
                    '<span style="color:var(--text-muted);">ч</span>' +
                '</span>' +
            '</label>';
        }).join('');

        document.getElementById('invoiceDebtInfo').innerHTML =
            '<div style="font-size:13px; color:var(--text-muted); margin-bottom:8px;">Проведено и не оплачено: <b>' +
                (data.total_hours || 0) + ' ч</b>. Можно уменьшить или увеличить часы.</div>' + rows;

        var warn = document.getElementById('invoicePendingWarning');
        if (data.has_pending_invoice) {
            document.getElementById('invoicePendingWarningText').textContent =
                'У ученика уже есть активная ссылка. Новая заменит её, если состав часов другой.';
            warn.style.display = 'block';
        } else {
            warn.style.display = 'none';
        }
    }

    function selectedItems() {
        var inputs = document.querySelectorAll('#invoiceDebtInfo .invoice-hours');
        var items = [];
        inputs.forEach(function (input) {
            var hours = parseFloat(input.value);
            if (hours > 0) {
                items.push({
                    student_subject_id: parseInt(input.getAttribute('data-subject-id'), 10),
                    hours: hours
                });
            }
        });
        return items;
    }

    function createAndSend() {
        if (!state.studentId) return;

        var btn = document.getElementById('invoiceCreateBtn');
        btn.disabled = true;
        btn.innerHTML = '<i class="bi bi-arrow-repeat" style="animation:spin 1s linear infinite;"></i> Создание...';

        var items = selectedItems();
        if (!items.length) {
            showToast('Укажите часы хотя бы по одному предмету', 'danger');
            btn.disabled = false;
            btn.innerHTML = '<i class="bi bi-link-45deg"></i> Сформировать ссылку';
            return;
        }
        InvoicesAPI.create(state.studentId, false, items)
            .then(function (data) {
                // Счёт создан. Теперь отправляем уведомление.
                state.transactionId = data.transaction_id;
                state.paymentLink = data.payment_link;

                return data;
            })
            .then(function (data) {
                renderDone(data);
            })
            .catch(function (err) {
                console.error('createAndSend error:', err);
                showToast('Ошибка: ' + (err.message || 'Не удалось создать счёт'), 'danger');
                btn.disabled = false;
                btn.innerHTML = '<i class="bi bi-link-45deg"></i> Сформировать ссылку';
            });
    }

    function renderDone(data) {
        document.getElementById('invoiceStepPreview').style.display = 'none';
        document.getElementById('invoiceStepDone').style.display = 'block';
        document.getElementById('invoiceCreateBtn').style.display = 'none';

        document.getElementById('invoicePaymentLink').value = data.payment_link || '';
        var hoursBox = document.getElementById('invoiceHours');
        if (hoursBox) hoursBox.textContent = (data.hours || 0) + ' ч';

        if (data.expires_at) {
            var d = new Date(data.expires_at);
            document.getElementById('invoiceExpires').textContent =
                d.toLocaleDateString('ru-RU') + ' ' +
                d.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' });
        } else {
            document.getElementById('invoiceExpires').textContent = '—';
        }

        document.getElementById('invoiceDoneTitle').textContent = 'Ссылка готова';
        document.getElementById('invoiceDoneMessage').textContent =
            'Скопируйте ссылку и отправьте её клиенту в своём мессенджере.';

        // Показываем блок песочницы (если бэкенд в sandbox-режиме)
        var sandboxBlock = document.getElementById('invoiceSandboxBlock');
        // Решение: показывать всегда, но при попытке в prod-режиме будет ошибка от бэка
        sandboxBlock.style.display = 'block';
    }

    function copyLink() {
        var input = document.getElementById('invoicePaymentLink');
        if (!input || !input.value) return;

        if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(input.value).then(function () {
                showToast('Ссылка скопирована', 'success');
            }).catch(function () {
                fallbackCopy(input);
            });
        } else {
            fallbackCopy(input);
        }
    }

    function fallbackCopy(input) {
        input.select();
        document.execCommand('copy');
        showToast('Ссылка скопирована', 'success');
    }

    function simulate() {
        if (!state.transactionId) return;

        var btns = document.querySelectorAll('#invoiceSandboxBlock button');
        btns.forEach(function (b) { b.disabled = true; });

        InvoicesAPI.simulate(state.transactionId)
            .then(function (data) {
                showToast('Оплата симулирована!', 'success');

                var r = data.result || {};
                var msg = 'Часов погашено занятиями: ' + (r.lessons_paid || 0);

                document.getElementById('invoiceDoneMessage').innerHTML =
                    '<span style="color:var(--success);"><i class="bi bi-check-circle-fill"></i> ' +
                    'Оплата прошла. ' + msg + '</span>';

                setTimeout(function () {
                    if (window.location && window.location.pathname.indexOf('/students/') === 0) {
                        window.location.reload();
                    }
                }, 2000);
            })
            .catch(function (err) {
                console.error('simulate error:', err);
                showToast('Ошибка: ' + (err.message || 'Не удалось симулировать'), 'danger');
                btns.forEach(function (b) { b.disabled = false; });
            });
    }

    // Экспорт
    window.InvoiceModal = {
        open: open,
        close: close,
        createAndSend: createAndSend,
        copyLink: copyLink,
        simulate: simulate,
    };

    // Закрытие по клику на фон / Escape
    document.addEventListener('click', function (e) {
        if (e.target && e.target.id === 'createInvoiceModal') {
            close();
        }
    });
    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') {
            var m = document.getElementById('createInvoiceModal');
            if (m && m.classList.contains('active')) close();
        }
    });

    console.log('✅ invoice.js загружен');
})();