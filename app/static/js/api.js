"use strict";

// ===== API для заявок =====
const LeadsAPI = {
    async list(params = {}) {
        const query = new URLSearchParams(params).toString();
        return apiFetch(`/api/leads?${query}`);
    },
    async get(id) {
        return apiFetch(`/api/leads/${id}`);
    },
    async create(data) {
        return apiFetch('/api/leads', {
            method: 'POST',
            body: JSON.stringify(data)
        });
    },
    async update(id, data) {
        return apiFetch(`/api/leads/${id}`, {
            method: 'PUT',
            body: JSON.stringify(data)
        });
    },
    async fix(id) {
        return apiFetch(`/api/leads/${id}/fix`, { method: 'POST' });
    },
    async unfix(id, reason) {
        return apiFetch(`/api/leads/${id}/unfix`, {
            method: 'POST',
            body: JSON.stringify({ reason })
        });
    },
    async transfer(id) {
        return apiFetch(`/api/leads/${id}/transfer`, { method: 'POST' });
    }
};

// ===== API для учеников =====
const StudentsAPI = {
    async list(params = {}) {
        const query = new URLSearchParams(params).toString();
        return apiFetch(`/api/students?${query}`);
    },
    async get(id) {
        return apiFetch(`/api/students/${id}`);
    },
    async create(data) {
        return apiFetch('/api/students', {
            method: 'POST',
            body: JSON.stringify(data)
        });
    },
    async update(id, data) {
        return apiFetch(`/api/students/${id}`, {
            method: 'PUT',
            body: JSON.stringify(data)
        });
    },
    async addSubject(studentId, data) {
        return apiFetch(`/api/students/${studentId}/subjects`, {
            method: 'POST',
            body: JSON.stringify(data)
        });
    },
    async togglePause(id, reason) {
        return apiFetch(`/api/students/${id}/pause`, {
            method: 'POST',
            body: JSON.stringify({ reason })
        });
    },
    async archive(id) {
        return apiFetch(`/api/students/${id}/archive`, { method: 'POST' });
    }
};

// ===== API для занятий =====
const LessonsAPI = {
    async list(params = {}) {
        const query = new URLSearchParams(params).toString();
        return apiFetch(`/api/lessons?${query}`);
    },
    async get(id) {
        return apiFetch(`/api/lessons/${id}`);
    },
    async create(data) {
        return apiFetch('/api/lessons', {
            method: 'POST',
            body: JSON.stringify(data)
        });
    },
    async close(id, outcome, comment = '') {
        return apiFetch(`/api/lessons/${id}/close`, {
            method: 'POST',
            body: JSON.stringify({ outcome, comment })
        });
    },
    async rollback(id, reason) {
        return apiFetch(`/api/lessons/${id}/rollback`, {
            method: 'POST',
            body: JSON.stringify({ reason })
        });
    },
    async move(id, data) {
        return apiFetch(`/api/lessons/${id}/move`, {
            method: 'POST',
            body: JSON.stringify(data)
        });
    }
};

// ===== API для счетов (Точка Банк) =====
const InvoicesAPI = {
    async getDebt(studentId) {
        return apiFetch(`/api/wallet/tutor/debt/${studentId}`);
    },
    async create(studentId, forceNew = false, items = null) {
        const body = { student_id: studentId, force_new: forceNew };
        if (items) body.items = items;
        return apiFetch('/api/wallet/tutor/create-invoice', {
            method: 'POST',
            body: JSON.stringify(body)
        });
    },
    async send(studentId, transactionId) {
        return apiFetch('/api/wallet/tutor/send-invoice', {
            method: 'POST',
            body: JSON.stringify({ student_id: studentId, transaction_id: transactionId })
        });
    },
    async simulate(transactionId) {
        return apiFetch('/api/wallet/tutor/simulate-payment', {
            method: 'POST',
            body: JSON.stringify({ transaction_id: transactionId })
        });
    }
};

// ===== API для домашних заданий =====
const AssignmentsAPI = {
    async list(params = {}) {
        const query = new URLSearchParams(params).toString();
        return apiFetch(`/api/assignments?${query}`);
    },
    async create(data) {
        return apiFetch('/api/assignments', {
            method: 'POST',
            body: JSON.stringify(data)
        });
    },
    async submit(id, report) {
        return apiFetch(`/api/assignments/${id}/submit`, {
            method: 'POST',
            body: JSON.stringify({ report })
        });
    },
    async review(id, verdict, comment = '') {
        return apiFetch(`/api/assignments/${id}/review`, {
            method: 'POST',
            body: JSON.stringify({ verdict, comment })
        });
    }
};

// ===== API для уведомлений =====
const NotificationsAPI = {
    async list(params = {}) {
        const query = new URLSearchParams(params).toString();
        return apiFetch(`/api/notifications?${query}`);
    },
    async markRead(id) {
        return apiFetch(`/api/notifications/${id}/read`, { method: 'POST' });
    },
    async markAllRead() {
        return apiFetch('/api/notifications/read-all', { method: 'POST' });
    }
};

// ===== API для аналитики =====
const AnalyticsAPI = {
    async dashboard(params = {}) {
        const query = new URLSearchParams(params).toString();
        return apiFetch(`/api/analytics/dashboard?${query}`);
    },
    async funnel(params = {}) {
        const query = new URLSearchParams(params).toString();
        return apiFetch(`/api/analytics/funnel?${query}`);
    },
    async cacleads(params = {}) {
        const query = new URLSearchParams(params).toString();
        return apiFetch(`/api/analytics/cacleads?${query}`);
    }
};

// ============================================================
// ЭКСПОРТ В WINDOW (чтобы другие скрипты видели)
// ============================================================
window.LeadsAPI = LeadsAPI;
window.StudentsAPI = StudentsAPI;
window.LessonsAPI = LessonsAPI;
window.InvoicesAPI = InvoicesAPI;
window.AssignmentsAPI = AssignmentsAPI;
window.NotificationsAPI = NotificationsAPI;
window.AnalyticsAPI = AnalyticsAPI;

// ============================================================
// БАЗОВЫЙ ФЕТЧ
// ============================================================
async function apiFetch(url, options = {}) {
    const defaultOptions = {
        headers: {
            'Content-Type': 'application/json',
        },
        credentials: 'same-origin'
    };

    try {
        const response = await fetch(url, { ...defaultOptions, ...options });

        if (!response.ok) {
            const errorData = await response.json().catch(() => ({}));
            throw new Error(errorData.error || `HTTP ${response.status}`);
        }

        return await response.json();
    } catch (error) {
        console.error('API Error:', error);
        window.showToast?.(error.message, 'error');
        throw error;
    }
}