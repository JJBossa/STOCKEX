(function () {
    const root = document.documentElement;
    const preferences = stockexPreferences;
    const desktop = window.matchMedia('(min-width: 992px)');
    let fontSize = parseInt(root.style.fontSize, 10);

    document.addEventListener('DOMContentLoaded', () => {
        const themeButton = document.getElementById('dark-mode-toggle');
        const themeIcon = document.getElementById('dark-mode-icon');
        function renderTheme() {
            const dark = root.dataset.bsTheme === 'dark';
            document.body.classList.toggle('dark-mode', dark);
            document.body.classList.toggle('light-mode', !dark);
            themeButton.setAttribute('aria-pressed', String(dark));
            themeIcon.className = dark ? 'bi bi-sun' : 'bi bi-moon-stars';
        }
        renderTheme();
        themeButton.addEventListener('click', () => {
            const dark = root.dataset.bsTheme !== 'dark';
            root.dataset.bsTheme = dark ? 'dark' : 'light';
            preferences.set('darkMode', String(dark));
            renderTheme();
        });

        const sidebar = document.getElementById('stockex-sidebar');
        if (!sidebar) return;
        const larger = document.getElementById('btn-aumentar-fuente');
        const smaller = document.getElementById('btn-disminuir-fuente');
        const contrast = document.getElementById('btn-alto-contraste');
        const atajosLetra = document.getElementById('stockex-atajos-letra');
        if (atajosLetra) {
            atajosLetra.checked = root.dataset.stockexAtajosLetra === 'true';
            atajosLetra.addEventListener('change', () => {
                root.dataset.stockexAtajosLetra = String(atajosLetra.checked);
                preferences.set('stockexAtajosLetra', String(atajosLetra.checked));
            });
        }
        for (const [button, step] of [[larger, 10], [smaller, -10]]) {
            button.addEventListener('click', event => {
                event.stopPropagation();
                fontSize = Math.max(80, Math.min(150, fontSize + step));
                root.style.fontSize = fontSize + '%';
                preferences.set('fontSize', fontSize);
            });
        }
        contrast.setAttribute('aria-pressed', root.dataset.stockexContrast);
        contrast.addEventListener('click', event => {
            event.stopPropagation();
            const value = String(root.dataset.stockexContrast !== 'true');
            root.dataset.stockexContrast = value;
            contrast.setAttribute('aria-pressed', value);
            preferences.set('altoContraste', value);
        });

        const toggle = document.getElementById('stockex-nav-toggle');
        const section = document.getElementById('stockex-section-title');
        function renderSection() {
            if (section.dataset.section !== 'inicio') return;
            const products = sidebar.querySelector('[data-stockex-section="productos"]');
            if (!products) return;
            const atProducts = location.hash === '#productos';
            const home = sidebar.querySelector('[data-stockex-section="inicio"]');
            if (atProducts) {
                home.removeAttribute('aria-current');
                products.setAttribute('aria-current', 'location');
                const group = products.closest('details');
                if (group) group.open = true;
            } else {
                products.removeAttribute('aria-current');
                home.setAttribute('aria-current', 'page');
            }
            section.textContent = atProducts ? products.textContent.trim() : home.textContent.trim();
        }
        renderSection();
        window.addEventListener('hashchange', renderSection);

        if (!window.bootstrap?.Offcanvas) {
            root.classList.remove('stockex-js');
            return;
        }
        root.classList.add('stockex-nav-ready');
        const drawer = bootstrap.Offcanvas.getOrCreateInstance(sidebar);
        const nav = sidebar.querySelector('.stockex-nav');
        let destination;
        function revelarSeccionActiva() {
            const activa = nav.querySelector('[aria-current]');
            if (!activa?.getClientRects().length) return;
            const enlace = activa.getBoundingClientRect();
            const panel = nav.getBoundingClientRect();
            if (enlace.top < panel.top || enlace.bottom > panel.bottom) {
                nav.scrollTop += enlace.top - panel.top - 8;
            }
        }
        function renderNavigation() {
            const expanded = desktop.matches
                ? root.dataset.stockexSidebar !== 'collapsed'
                : sidebar.matches('.show, .showing');
            const label = desktop.matches
                ? (expanded ? 'Plegar navegación' : 'Expandir navegación')
                : (expanded ? 'Cerrar navegación' : 'Abrir navegación');
            toggle.setAttribute('aria-expanded', String(expanded));
            toggle.setAttribute('aria-label', label);
            toggle.title = label;
        }
        renderNavigation();
        if (desktop.matches) revelarSeccionActiva();
        desktop.addEventListener('change', renderNavigation);
        toggle.addEventListener('click', () => {
            if (desktop.matches) {
                const collapsed = root.dataset.stockexSidebar !== 'collapsed';
                root.dataset.stockexSidebar = collapsed ? 'collapsed' : 'expanded';
                preferences.set('stockexSidebarCollapsed', String(collapsed));
                renderNavigation();
            } else {
                drawer.toggle(toggle);
            }
        });
        sidebar.addEventListener('shown.bs.offcanvas', () => {
            renderNavigation();
            revelarSeccionActiva();
        });
        sidebar.addEventListener('hidden.bs.offcanvas', () => {
            renderNavigation();
            (destination || toggle).focus();
            destination = null;
        });
        sidebar.addEventListener('click', event => {
            const summary = event.target.closest('.stockex-nav-summary');
            if (summary && desktop.matches && root.dataset.stockexSidebar === 'collapsed') {
                event.preventDefault();
                summary.parentElement.open = true;
                toggle.click();
                return;
            }
            const link = event.target.closest('a.stockex-nav-link');
            if (!link || desktop.matches || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
            const target = new URL(link.href);
            if (target.pathname === location.pathname && target.search === location.search && target.hash) {
                destination = document.getElementById(target.hash.slice(1));
                drawer.hide();
            }
        });
    });
})();

// Atajo de búsqueda rápida por código de barras.
document.addEventListener('keydown', event => {
    if (document.documentElement.dataset.stockexAtajosLetra !== 'true' || event.defaultPrevented ||
        event.key.toLowerCase() !== 'f' || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey ||
        event.target.closest('input, textarea, select, [contenteditable="true"], [role="dialog"]')) return;
    const search = document.getElementById('search-input');
    if (search) {
        event.preventDefault();
        search.focus();
        search.select();
    }
});
