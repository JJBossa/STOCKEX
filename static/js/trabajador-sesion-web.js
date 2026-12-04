// URL estable para retirar los trabajadores instalados en versiones anteriores.
self.addEventListener("install", evento => evento.waitUntil(self.skipWaiting()));

self.addEventListener("activate", evento => evento.waitUntil((async () => {
    await self.clients.claim();
    await self.registration.unregister();

    // Al sustituir al trabajador anterior se cierran sus conexiones. Si otra
    // conexión sigue abierta, IndexedDB completa el borrado cuando se cierre.
    await new Promise(resolve => {
        const solicitud = indexedDB.deleteDatabase("stockex-pestanas");
        solicitud.onsuccess = solicitud.onerror = solicitud.onblocked = resolve;
    });
})()));

// Permite que un documento STK-10E4D todavía abierto vuelva a usar sus enlaces
// y formularios nativos cuando recibe el cambio de controlador.
self.addEventListener("message", evento => {
    if (evento.data?.consultarNavegacion) {
        evento.ports[0]?.postMessage({navegacionNativa: true});
    }
});
