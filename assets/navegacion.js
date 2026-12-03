// Solo acepta mensajes de los iframes de mapas propios y pulsa un botón Dash existente.
window.addEventListener("message", function (event) {
    if (event.origin !== window.location.origin || !event.data) return;
    const client = event.data.type === "solar-map-client" && typeof event.data.cid === "string";
    const location = event.data.type === "solar-map-location" && typeof event.data.iid === "string";
    if (!client && !location) return;
    for (const frame of document.querySelectorAll(".solar-map-frame > iframe")) {
        if (frame.contentWindow !== event.source) continue;
        const button = Array.from(frame.parentElement.querySelectorAll(client ? "button[data-map-client]" : "button[data-map-location]")).find(b => client ? b.dataset.mapClient === event.data.cid : b.dataset.mapLocation === event.data.iid);
        if (button) button.click();
        return;
    }
});
