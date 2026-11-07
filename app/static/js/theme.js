// ============================================
// УПРАВЛЕНИЕ ТЕМОЙ - theme.js
// ============================================

(function() {
    'use strict';

    // Переключение темы
    window.toggleTheme = function() {
        var html = document.documentElement;
        var currentTheme = html.getAttribute('data-theme');
        var newTheme = currentTheme === 'dark' ? 'light' : 'dark';
        html.setAttribute('data-theme', newTheme);
        localStorage.setItem('theme', newTheme);
        updateThemeUI(newTheme);
    };

    // Обновление UI переключателя
    window.updateThemeUI = function(theme) {
        var track = document.querySelector('.toggle-track');
        if (track) {
            track.classList.toggle('active', theme === 'dark');
        }
        var label = document.querySelector('.toggle-label');
        if (label) {
            var icon = label.querySelector('i');
            var text = label.querySelector('span');
            if (theme === 'dark') {
                if (icon) icon.className = 'bi bi-moon-fill';
                if (text) text.textContent = 'Тёмная';
            } else {
                if (icon) icon.className = 'bi bi-sun-fill';
                if (text) text.textContent = 'Светлая';
            }
        }
    };

    // Загрузка сохранённой темы
    window.loadSavedTheme = function() {
        var savedTheme = localStorage.getItem('theme') || 'light';
        document.documentElement.setAttribute('data-theme', savedTheme);
        updateThemeUI(savedTheme);
    };

    // Автоматическая загрузка при DOMContentLoaded
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', loadSavedTheme);
    } else {
        loadSavedTheme();
    }

})();