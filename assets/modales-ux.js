/* Navegación y avisos de formularios; no modifica las reglas de negocio. */
(function () {
    'use strict';
    let view = null, dirty = false, scheduled = false;
    let visibleWarnings = new Map();
    const toasts = new Map();
    const NS = 'http://www.w3.org/2000/svg';
    const marker = () => document.querySelector('#modal-body [data-solar-modal-view]');
    function identity() {
        const el = marker();
        if (!el || !el.getClientRects().length) return null;
        return el.dataset.solarModalView + '|' + el.dataset.solarModalRevision;
    }
    function dropToast(key) {
        const entry = toasts.get(key);
        if (!entry) return;
        clearTimeout(entry.timer);
        entry.node.remove();
        toasts.delete(key);
    }
    function resetScroll(el) {
        const body = el.closest('.modal-body');
        if (body) body.scrollTop = 0;
    }
    function icon(level) {
        const svg = document.createElementNS(NS, 'svg');
        svg.setAttribute('viewBox', '0 0 24 24');
        svg.setAttribute('width', '20'); svg.setAttribute('height', '20');
        svg.setAttribute('aria-hidden', 'true');
        svg.setAttribute('fill', 'none'); svg.setAttribute('stroke', 'currentColor');
        svg.setAttribute('stroke-width', '1.8'); svg.setAttribute('stroke-linecap', 'round');
        const outline = document.createElementNS(NS, 'path');
        outline.setAttribute('d', level === 'error' ? 'M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18' : 'M12 3 2.5 20h19L12 3Z');
        const mark = document.createElementNS(NS, 'path');
        mark.setAttribute('d', 'M12 9v4m0 3h.01');
        svg.append(outline, mark); return svg;
    }
    function announce(key, message, level) {
        if (toasts.has(key)) return;
        let host = document.getElementById('solar-avisos-ux');
        if (!host) {
            host = document.createElement('div'); host.id = 'solar-avisos-ux';
            host.setAttribute('aria-live', 'polite'); host.setAttribute('aria-relevant', 'additions');
            document.body.append(host);
        }
        // No llenar la pantalla: los mensajes de origen permanecen visibles.
        if (toasts.size >= 2) dropToast(toasts.keys().next().value);
        const node = document.createElement('div');
        node.className = 'solar-toast-ux solar-toast-' + level;
        const text = document.createElement('div');
        const title = document.createElement('strong'); title.textContent = level === 'error' ? 'Revisa los datos' : 'Aviso';
        const detail = document.createElement('div'); detail.textContent = message;
        text.append(title, detail);
        const close = document.createElement('button'); close.type = 'button'; close.textContent = '×';
        close.className = 'solar-toast-close'; close.setAttribute('aria-label', 'Cerrar aviso');
        close.addEventListener('click', () => dropToast(key));
        node.append(icon(level), text, close); host.append(node);
        toasts.set(key, {node, timer: setTimeout(() => dropToast(key), level === 'error' ? 12000 : 8000)});
    }
    function refresh() {
        scheduled = false;
        const current = identity();
        if (current !== view) {
            view = current; dirty = marker()?.dataset.solarModalDirty === "1";
            visibleWarnings = new Map();
            for (const key of toasts.keys()) dropToast(key);
            const el = marker();
            if (current && el) resetScroll(el);
        }
        const next = new Map();
        if (current) {
            document.querySelectorAll('.modal.show [data-solar-aviso], #modal-body [data-solar-aviso], #modal-feedback [data-solar-aviso]').forEach(el => {
                if (!el.getClientRects().length) return;
                const level = el.dataset.solarAviso;
                const message = (el.querySelector('.solar-aviso-texto') || el).textContent.trim();
                if (!message) return;
                const key = level + ':' + message;
                next.set(key, {message, level});
                if (!visibleWarnings.has(key)) announce(key, message, level);
            });
        }
        for (const key of visibleWarnings.keys()) if (!next.has(key)) dropToast(key);
        visibleWarnings = next;
    }
    function schedule() {
        if (!scheduled) { scheduled = true; requestAnimationFrame(refresh); }
    }
    function fieldOf(node) {
        for (let el = node; el && el.id !== 'modal-body'; el = el.parentElement) {
            if (!el.id) continue;
            try { if (['field', 'date-field'].includes(JSON.parse(el.id).type)) return el; } catch (_) { /* ID normal */ }
        }
        return null;
    }
    function markField(event) {
        const el = event.target;
        if (!event.isTrusted || !view || !el.closest('#modal-body') || !fieldOf(el)) return;
        // Escribir en la búsqueda del selector no equivale a cambiar su valor.
        if (el.matches('input[role="combobox"], input[type="search"], .Select-input input')) return;
        if (el.matches('input:not([type="button"]), textarea, select')) dirty = true;
    }
    // Normalizar únicamente el texto de búsqueda, nunca el nombre de la ficha.
    function normalizarBusqueda(event) {
        const el = event.target;
        if (event.isComposing || !(el instanceof HTMLInputElement) || !el.closest('.solar-busqueda-cliente')) return;
        const value = el.value.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
        if (value === el.value) return;
        const pos = el.selectionStart;
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, value);
        if (pos !== null) { try { el.setSelectionRange(pos, pos); } catch (_) {} }
    }
    document.addEventListener('input', normalizarBusqueda, true);
    document.addEventListener('input', markField, true);
    document.addEventListener('change', markField, true);
    // El DatePicker de Dash selecciona días con mouseup o teclado, no con
    // el evento change del input nativo. Mantener la protección de borradores.
    function marcaDiaCalendario(event) {
        const dia = event.target.closest('.dash-datepicker-calendar-date-inside, .dash-datepicker-calendar-date-outside');
        if (event.isTrusted && view && dia?.closest('#modal-body .solar-campo-fecha') &&
            dia.getAttribute('aria-disabled') !== 'true' &&
            !dia.classList.contains('dash-datepicker-calendar-date-selected')) dirty = true;
    }
    document.addEventListener('mouseup', marcaDiaCalendario, true);
    document.addEventListener('keydown', event => {
        if (event.key === 'Enter' || event.key === ' ') marcaDiaCalendario(event);
        if (!event.isTrusted || !view || !event.target.closest('#modal-body') || !fieldOf(event.target)) return;
        if (event.key === 'Enter' && event.target.matches('[role="combobox"], .Select-input input')) dirty = true;
    }, true);
    document.addEventListener('click', event => {
        const el = event.target;
        if (!view || !el.closest('.modal')) return;
        if (event.isTrusted && ((el.closest('[role="option"], .Select-option, .VirtualizedSelectOption, .Select-clear-zone') && !el.closest('.dash-datepicker-content')) || el.closest('#alta-conservar-coordenadas, #propuesta-aplicar-sugerencia, #alta-resultados-direccion [role="option"]'))) {
            dirty = true;
        }
        const button = el.closest('button');
        if (!button) return;
        const kind = marker()?.dataset.solarModalKind;
        // Volver desde la revisión conserva el borrador; la X sí lo descarta.
        if (kind === 'edit-confirm' && button.id === 'close-modal') return;
        if (kind === 'edit') {
            const review = [...document.querySelectorAll('#modal-body button')].find(b => {
                try { return JSON.parse(b.id).kind === 'edit-review'; } catch (_) { return false; }
            });
            if (review && !review.disabled) dirty = true;
        }
        if (!dirty) return;
        let exits = ['close-modal', 'close-modal-all'].includes(button.id);
        if (!exits) {
            try { exits = JSON.parse(button.id).type === 'open-modal'; } catch (_) { /* ID normal */ }
        }
        if (exits && !window.confirm('Hay cambios sin guardar. ¿Quieres salir de este formulario y descartarlos?')) {
            event.preventDefault(); event.stopImmediatePropagation();
        }
    }, true);
    // Consulta de agenda: panel auxiliar no modal. No toca los datos del formulario.
    let consultaDrag = null;
    const panelConsulta = () => document.getElementById('propuesta-agenda-modal');
    function posicionConsulta(panel, x, y) {
        const r = panel.getBoundingClientRect(), margen = 8;
        const limitar = (v, max) => Math.max(margen, Math.min(v, Math.max(margen, max)));
        panel.style.left = limitar(x, innerWidth - r.width - margen) + 'px';
        panel.style.top = limitar(y, innerHeight - r.height - margen) + 'px';
        panel.style.right = 'auto';
    }
    function reiniciarConsulta(panel) {
        if (!panel) return;
        panel.style.removeProperty('left'); panel.style.removeProperty('top'); panel.style.removeProperty('right');
    }
    document.addEventListener('pointerdown', e => {
        const cab = e.target.closest('.solar-consulta-agenda-header');
        if (!cab || e.target.closest('button') || e.button !== 0 || !e.isPrimary) return;
        const panel = cab.closest('.solar-consulta-flotante');
        if (!panel || panel.hidden) return;
        const r = panel.getBoundingClientRect();
        consultaDrag = {panel, cab, id:e.pointerId, x:e.clientX, y:e.clientY, left:r.left, top:r.top};
        cab.setPointerCapture(e.pointerId);
    });
    document.addEventListener('pointermove', e => {
        const d = consultaDrag;
        if (!d || d.id !== e.pointerId || !d.panel.isConnected || d.panel.hidden) return;
        posicionConsulta(d.panel, d.left + e.clientX - d.x, d.top + e.clientY - d.y);
    });
    function finConsulta(e) {if (consultaDrag?.id === e.pointerId) consultaDrag = null;}
    for (const tipo of ['pointerup','pointercancel','lostpointercapture']) document.addEventListener(tipo, finConsulta);
    document.addEventListener('keydown', e => {
        if (!e.target.matches('.solar-consulta-agenda-header')) return;
        const panel = e.target.closest('.solar-consulta-flotante');
        if (!panel || panel.hidden) return;
        const delta = {ArrowLeft:[-20,0],ArrowRight:[20,0],ArrowUp:[0,-20],ArrowDown:[0,20]}[e.key];
        if (!delta) return;
        e.preventDefault(); const r = panel.getBoundingClientRect();
        posicionConsulta(panel, r.left + delta[0], r.top + delta[1]);
    });
    document.addEventListener('click', e => {
        if (e.target.closest('#propuesta-consultar-agenda')) reiniciarConsulta(panelConsulta());
        if (e.target.closest('#propuesta-agenda-cerrar')) {
            consultaDrag = null; reiniciarConsulta(panelConsulta());
            document.getElementById('propuesta-consultar-agenda')?.focus();
        }
    });
    window.addEventListener('resize', () => {
        const panel = panelConsulta();
        if (panel && !panel.hidden && panel.style.left) {
            const r = panel.getBoundingClientRect(); posicionConsulta(panel, r.left, r.top);
        }
    });
    const observer = new MutationObserver(schedule);
    function start() {
        observer.observe(document.body, {childList: true, subtree: true, characterData: true, attributes: true,
            attributeFilter: ['class', 'style', 'data-solar-modal-view', 'data-solar-modal-revision', 'data-solar-aviso']});
        schedule();
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, {once: true});
    else start();
})();
