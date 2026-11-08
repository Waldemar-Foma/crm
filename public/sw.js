self.addEventListener('install', function () {
    self.skipWaiting();
});

self.addEventListener('activate', function (event) {
    event.waitUntil(self.clients.claim());
});

self.addEventListener('push', function (event) {
    var payload = { title: 'TutorDesk', body: '', icon: '/icons/icon-192.png', url: '/' };
    if (event.data) {
        try {
            var parsed = event.data.json();
            if (parsed && typeof parsed === 'object') {
                payload.title = parsed.title || payload.title;
                payload.body = parsed.body || '';
                payload.icon = parsed.icon || payload.icon;
                payload.url = parsed.url || payload.url;
            }
        } catch (error) {
            payload.body = event.data.text();
        }
    }
    event.waitUntil(self.registration.showNotification(payload.title, {
        body: payload.body,
        icon: payload.icon,
        data: { url: payload.url }
    }));
});

self.addEventListener('notificationclick', function (event) {
    event.notification.close();
    var url = (event.notification.data && event.notification.data.url) || '/';
    event.waitUntil(clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (windows) {
        for (var i = 0; i < windows.length; i++) {
            if (windows[i].url.indexOf(url) !== -1 && 'focus' in windows[i]) {
                return windows[i].focus();
            }
        }
        if (clients.openWindow) return clients.openWindow(url);
    }));
});
