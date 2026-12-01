(() => {
    const form = document.querySelector('.stockex-login form');
    const password = form.elements.password;
    const toggle = form.querySelector('.stockex-login-toggle');
    const icon = toggle.querySelector('.bi');
    const capsWarning = form.querySelector('.stockex-login-caps');
    const submit = form.querySelector('button[type="submit"]');

    function setPasswordVisible(visible) {
        const type = visible ? 'text' : 'password';
        if (password.type === type) return;

        const {selectionStart, selectionEnd, selectionDirection} = password;
        password.type = type;
        if (selectionStart !== null && selectionEnd !== null) {
            password.setSelectionRange(selectionStart, selectionEnd, selectionDirection);
        }
        toggle.setAttribute('aria-label', visible ? 'Ocultar contraseña' : 'Mostrar contraseña');
        toggle.setAttribute('aria-pressed', String(visible));
        icon.classList.toggle('bi-eye', !visible);
        icon.classList.toggle('bi-eye-slash', visible);
    }

    toggle.addEventListener('mousedown', event => {
        if (event.button === 0 && document.activeElement === password) event.preventDefault();
    });
    toggle.addEventListener('click', () => setPasswordVisible(password.type === 'password'));
    toggle.hidden = false;

    function updateCapsWarning(event) {
        // El atajo global de Escape limpia entradas de texto, incluida una clave visible.
        if (event.key === 'Escape') event.stopPropagation();
        const message = event.getModifierState('CapsLock') ? 'Bloq Mayús está activo.' : '';
        if (capsWarning.textContent !== message) capsWarning.textContent = message;
    }

    password.addEventListener('keydown', updateCapsWarning);
    password.addEventListener('keyup', updateCapsWarning);
    password.addEventListener('blur', () => { capsWarning.textContent = ''; });

    const trabajador = navigator.serviceWorker;
    const aviso = form.querySelector("#stockex-login-pestana");
    let preparando = false;
    function instalar() {
        if (!trabajador) return Promise.reject(new Error("Service Worker no disponible"));
        return trabajador.register(form.dataset.worker).then(() => trabajador.ready);
    }
    let registro = instalar().catch(() => null);

    form.addEventListener('submit', async event => {
        if (!trabajador?.controller) {
            event.preventDefault();
            if (preparando) return;
            preparando = true;
            let cambio;
            const listo = new Promise(resolve => {
                cambio = () => resolve(Boolean(trabajador?.controller));
                trabajador?.addEventListener("controllerchange", cambio, {once: true});
            });
            const control = await Promise.race([
                registro.then(instalado => instalado && (trabajador.controller || listo)),
                new Promise(resolve => setTimeout(() => resolve(false), 5000)),
            ]);
            trabajador?.removeEventListener("controllerchange", cambio);
            preparando = false;
            if (control) form.requestSubmit();
            else {
                registro = instalar().catch(() => null);
                aviso.textContent = "No pudimos proteger esta pestaña. Usa una conexión segura y habilita el almacenamiento del navegador. Luego vuelve a intentar.";
                aviso.hidden = false;
            }
            return;
        }
        if (submit.getAttribute('aria-disabled') === 'true') {
            event.preventDefault();
            return;
        }
        setPasswordVisible(false);
        submit.setAttribute('aria-disabled', 'true');
    });
    window.addEventListener('pagehide', () => setPasswordVisible(false));
    window.addEventListener('pageshow', event => {
        if (event.persisted) submit.removeAttribute('aria-disabled');
    });

    form.querySelector('[aria-invalid="true"], #stockex-login-error')?.focus();
})();
