(function () {
    'use strict';
    const root = document.documentElement;
    const key = 'solar-orbita-collapsed';
    try { root.dataset.orbitaCollapsed = sessionStorage.getItem(key) === 'false' ? 'false' : 'true'; } catch (_) { root.dataset.orbitaCollapsed = 'true'; }
    function sync() {
        const button = document.getElementById('orbita-menu-toggle');
        if (button) button.setAttribute('aria-expanded', String(root.dataset.orbitaCollapsed !== 'true'));
        const label = document.getElementById('orbita-menu-label');
        const menuText = root.dataset.orbitaCollapsed === 'true' ? 'Expandir menú' : 'Plegar menú';
        if (label && label.textContent !== menuText) label.textContent = menuText;
        if (button) button.title = menuText;
        const mode = document.getElementById('solar-mode-toggle');
        const modeLabel = document.getElementById('solar-mode-label');
        const dark = root.dataset.solarMode === 'dark';
        const text = dark ? 'Modo claro' : 'Modo oscuro';
        if (modeLabel && modeLabel.textContent !== text) modeLabel.textContent = text;
        if (mode) { mode.title = 'Activar ' + text.toLowerCase(); mode.setAttribute('aria-label', mode.title); mode.setAttribute('aria-pressed', String(dark)); }
        document.querySelectorAll('#page .nav-label').forEach(function(label) {
            const name = label.querySelector('.orbita-nav-text');
            if (name && label.title !== name.textContent) label.title = name.textContent;
        });
    }
    document.addEventListener('click', function(e) {
        if (!e.target.closest) return;
        if (e.target.closest('#solar-mode-toggle')) {
            const mode = root.dataset.solarMode === 'dark' ? 'light' : 'dark';
            root.dataset.solarMode = mode; root.dataset.bsTheme = mode;
            try { localStorage.setItem('solar-manager-appearance', mode); } catch (_) {}
            sync(); return;
        }
        if (!e.target.closest('#orbita-menu-toggle')) return;
        root.dataset.orbitaCollapsed = String(root.dataset.orbitaCollapsed !== 'true');
        try { sessionStorage.setItem(key, root.dataset.orbitaCollapsed); } catch (_) {}
        sync();
        requestAnimationFrame(function(){ window.dispatchEvent(new Event('resize')); });
    });
    new MutationObserver(sync).observe(document.documentElement, {childList:true, subtree:true});
    sync();
})();
