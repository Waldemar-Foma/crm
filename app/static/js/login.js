// app/static/js/login.js
document.addEventListener('DOMContentLoaded', function() {
    // ===== Показать/скрыть пароль =====
    const togglePassword = document.getElementById('togglePassword');
    const passwordInput = document.getElementById('password');
    
    if (togglePassword && passwordInput) {
        togglePassword.addEventListener('click', function() {
            const type = passwordInput.getAttribute('type') === 'password' ? 'text' : 'password';
            passwordInput.setAttribute('type', type);
            this.innerHTML = type === 'password' 
                ? '<i class="bi bi-eye-fill"></i>' 
                : '<i class="bi bi-eye-slash-fill"></i>';
        });
    }

    // ===== Заполнение из демо-аккаунтов =====
    document.querySelectorAll('.demo-btn').forEach(btn => {
        btn.addEventListener('click', function() {
            const email = this.dataset.email;
            const pass = this.dataset.pass;
            
            const emailInput = document.getElementById('email');
            const passInput = document.getElementById('password');
            
            if (emailInput) {
                emailInput.value = email;
                emailInput.focus();
                emailInput.style.borderColor = '#6C5CE7';
                setTimeout(() => {
                    emailInput.style.borderColor = '';
                }, 1500);
            }
            
            if (passInput) {
                passInput.value = pass;
            }

            // Визуальная обратная связь
            this.style.background = '#f0f4ff';
            this.style.borderColor = '#6C5CE7';
            setTimeout(() => {
                this.style.background = '';
                this.style.borderColor = '';
            }, 1500);
        });
    });

    // ===== Автозаполнение (двойной клик = быстрый вход) =====
    document.querySelectorAll('.demo-btn').forEach(btn => {
        btn.addEventListener('dblclick', function() {
            const email = this.dataset.email;
            const pass = this.dataset.pass;
            
            document.getElementById('email').value = email;
            document.getElementById('password').value = pass;
            
            // Автоматическая отправка формы
            const form = document.querySelector('.login-form');
            if (form) {
                form.submit();
            }
        });
    });

    // ===== Валидация при вводе =====
    const emailInput = document.getElementById('email');
    if (emailInput) {
        emailInput.addEventListener('blur', function() {
            const email = this.value.trim();
            if (email && !isValidEmail(email)) {
                this.style.borderColor = '#dc2626';
                this.style.boxShadow = '0 0 0 4px rgba(220, 38, 38, 0.08)';
            } else {
                this.style.borderColor = '';
                this.style.boxShadow = '';
            }
        });

        emailInput.addEventListener('input', function() {
            this.style.borderColor = '';
            this.style.boxShadow = '';
        });
    }

    function isValidEmail(email) {
        return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
    }
});