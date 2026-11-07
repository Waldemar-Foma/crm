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
        var debt = data.debt || { amount: 0, lessons: [], lessons_count: 0 };

        if (debt.amount <= 0) {
            document.getElementById('invoiceDebtInfo').innerHTML =
                '<div style="text-align:center; padding:20px; color:var(--success);">' +
                    '<i class="bi bi-check-circle-fill" style="font-size:32px;"></i>' +
                    '<p style="margin-top:8px; font-weight:600;">Задолженности нет</p>' +
                    '<p style="font-size:13px; color:var(--text-muted);">У ученика нет неоплаченных занятий</p>' +
                '</div>';
            document.getElementById('invoiceCreateBtn').disabled = true;
            return;
        }

        document.getElementById('invoiceCreateBtn').disabled = false;

        var lessonsHtml = (debt.lessons || []).map(function (l) {
            return '<div style="display:flex; justify-content:space-between; padding:8px 0; border-bottom:1px solid var(--border-light, #F0F1F3); font-size:13px;">' +
                '<div>' +
                    '<div style="font-weight:600;">' + l.date + ' · ' + l.subject + '</div>' +
                    '<div style="color:var(--text-muted); font-size:12px;">' + l.hours + ' ч × ' + formatMoney(l.client_price) + '</div>' +
                '</div>' +
                '<div style="font-weight:600; white-space:nowrap;">' + formatMoney(l.amount) + '</div>' +
            '</div>';
        }).join('');

        document.getElementById('invoiceDebtInfo').innerHTML =
            '<div style="background:var(--gray-50, #F9FAFB); border-radius:8px; padding:16px;">' +
                '<div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">' +
                    '<span style="font-size:13px; color:var(--text-muted);">Задолженность</span>' +
                    '<span style="font-size:22px; font-weight:700; color:var(--danger, #DC2626);">' +
                        formatMoney(debt.amount) +
                    '</span>' +
                '</div>' +
                '<div style="font-size:13px; color:var(--text-muted);">' +
                    'Неоплаченных занятий: <b>' + debt.lessons_count + '</b>' +
                '</div>' +
            '</div>' +
            (lessonsHtml ? '<div style="margin-top:12px;">' + lessonsHtml + '</div>' : '');

        // Есть ли живая PENDING-транзакция
        if (data.has_pending_invoice) {
            var p = data.pending_invoice;
            var warn = document.getElementById('invoicePendingWarning');
            var text = document.getElementById('invoicePendingWarningText');
            var sameAmount = Math.round(p.amount) === Math.round(debt.amount);

            if (sameAmount) {
                text.textContent = 'У ученика уже есть активный счёт на эту сумму. Будет использован он же.';
            } else {
                text.textContent = 'Задолженность изменилась: старая ссылка на ' +
                    formatMoney(p.amount) + ', новая — на ' + formatMoney(debt.amount) +
                    '. Старая будет аннулирована.';
            }
            warn.style.display = 'block';
        } else {
            document.getElementById('invoicePendingWarning').style.display = 'none';
        }
    }

    function createAndSend() {
        if (!state.studentId) return;

        var btn = document.getElementById('invoiceCreateBtn');
        btn.disabled = true;
        btn.innerHTML = '<i class="bi bi-arrow-repeat" style="animation:spin 1s linear infinite;"></i> Создание...';

        InvoicesAPI.create(state.studentId, false)
            .then(function (data) {
                // Счёт создан. Теперь отправляем уведомление.
                state.transactionId = data.transaction_id;
                state.paymentLink = data.payment_link;

                return InvoicesAPI.send(state.studentId, data.transaction_id)
                    .then(function () {
                        return data;
                    })
                    .catch(function (sendErr) {
                        // Если отправка упала — всё равно показываем счёт,
                        // но сообщаем, что уведомление не ушло.
                        console.warn('send-invoice error:', sendErr);
                        return Object.assign(data, { _sendFailed: true });
                    });
            })
            .then(function (data) {
                renderDone(data);
            })
            .catch(function (err) {
                console.error('createAndSend error:', err);
                showToast('Ошибка: ' + (err.message || 'Не удалось создать счёт'), 'danger');
                btn.disabled = false;
                btn.innerHTML = '<i class="bi bi-send"></i> Создать и отправить';
            });
    }

    function renderDone(data) {
        document.getElementById('invoiceStepPreview').style.display = 'none';
        document.getElementById('invoiceStepDone').style.display = 'block';
        document.getElementById('invoiceCreateBtn').style.display = 'none';

        document.getElementById('invoicePaymentLink').value = data.payment_link || '';
        document.getElementById('invoiceAmount').textContent = formatMoney(data.amount);

        if (data.expires_at) {
            var d = new Date(data.expires_at);
            document.getElementById('invoiceExpires').textContent =
                d.toLocaleDateString('ru-RU') + ' ' +
                d.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' });
        } else {
            document.getElementById('invoiceExpires').textContent = '—';
        }

        if (data._sendFailed) {
            document.getElementById('invoiceDoneTitle').textContent = 'Счёт создан';
            document.getElementById('invoiceDoneMessage').innerHTML =
                '<span style="color:var(--warning-dark, #92400E);">' +
                    '<i class="bi bi-exclamation-triangle-fill"></i> ' +
                    'Уведомление не отправилось, но ссылка активна.' +
                '</span>';
        } else {
            document.getElementById('invoiceDoneTitle').textContent = 'Счёт создан и отправлен';
            document.getElementById('invoiceDoneMessage').textContent =
                'Ученик получил уведомление со ссылкой на оплату.';
        }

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
                var msg = 'Уроков погашено: ' + (r.lessons_paid || 0) +
                    ', списано: ' + formatMoney(r.total_spent || 0) +
                    ', остаток: ' + formatMoney(r.remaining_balance || 0);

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