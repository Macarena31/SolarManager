/* Identidad corporativa y preferencia de apariencia. */
(function () {
    'use strict';
    const root = document.documentElement;
    root.dataset.solarTheme = 'prisma-solar';
    let mode = 'light';
    try { if (localStorage.getItem('solar-manager-appearance') === 'dark') mode = 'dark'; } catch (_) {}
    root.dataset.solarMode = mode;
    root.dataset.bsTheme = mode;
})();
