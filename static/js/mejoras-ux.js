// Para valores de texto dentro de fragmentos HTML de los formularios heredados.
function escaparTextoHTML(valor) {
    return String(valor).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

/**
 * Mejoras de UX/UI y Accesibilidad para STOCKEX
 */

// ===== ATAJOS DE TECLADO GLOBALES =====
document.addEventListener('keydown', function(e) {
    if (e.defaultPrevented || e.target.closest('dialog, [role="dialog"], .dropdown-menu, [contenteditable="true"]')) return;
    // Solo si no estamos escribiendo en un input/textarea
    if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA' || e.target.tagName === 'SELECT') {
        // Permitir algunos atajos incluso en inputs
        if (e.key === 'Escape') {
            // Cerrar modales o limpiar búsqueda
            const modales = document.querySelectorAll('.modal.show');
            modales.forEach(modal => {
                const bsModal = window.bootstrap?.Modal.getInstance(modal);
                if (bsModal) bsModal.hide();
            });
            
            // Limpiar búsqueda si está enfocado
            if (e.target.type === 'search' && !e.target.closest('[data-buscador-manual], [data-buscador-productos]')) {
                e.target.value = '';
                e.target.dispatchEvent(new Event('input'));
            }
        }
        return;
    }
    
    // Atajos globales (solo fuera de inputs)
    const key = e.key.toLowerCase();
    const ctrl = e.ctrlKey || e.metaKey;
    const shift = e.shiftKey;
    
    // Ctrl/Cmd + K: Buscar (focus en búsqueda)
    if (ctrl && key === 'k') {
        e.preventDefault();
        const searchInput = document.querySelector('input[type="text"][placeholder*="Buscar"], input[type="search"]');
        if (searchInput) {
            searchInput.focus();
            searchInput.select();
        }
    }
    
    // Ctrl/Cmd + /: Mostrar ayuda
    if (ctrl && key === '/') {
        e.preventDefault();
        const helpButton = document.getElementById('btn-ayuda-flotante');
        if (helpButton) helpButton.click();
    }
    
    const atajosLetra = document.documentElement.dataset.stockexAtajosLetra === 'true';
    if (atajosLetra && !ctrl && !shift && !e.altKey) {
        const destinos = {
            g: 'a[data-stockex-section="inicio"]',
            v: 'a[data-stockex-section="pos"]',
            d: 'a[href*="dashboard"]',
        };
        const destino = destinos[key] && document.querySelector(destinos[key]);
        if (destino) {
            e.preventDefault();
            destino.click();
        }
    }

    // Escape: Cerrar modales, limpiar filtros
    if (key === 'escape') {
        const modales = document.querySelectorAll('.modal.show');
        modales.forEach(modal => {
            const bsModal = window.bootstrap?.Modal.getInstance(modal);
            if (bsModal) bsModal.hide();
        });
    }
});

// ===== BÚSQUEDA CON AUTOCOMPLETADO =====
function initAutocompletado() {
    const searchInputs = document.querySelectorAll('input[data-autocompletar-productos]');
    
    searchInputs.forEach(input => {
        if (input.closest('[data-buscador-manual], [data-buscador-productos]')) return;
        let timeoutId = null;
        let autocompleteContainer = null;
        
        // Crear contenedor de autocompletado
        function crearAutocompleteContainer() {
            if (autocompleteContainer) return autocompleteContainer;
            
            autocompleteContainer = document.createElement('div');
            autocompleteContainer.className = 'autocomplete-container position-absolute';
            autocompleteContainer.style.cssText = 'z-index: 1000; max-height: 300px; overflow-y: auto; display: none; width: 100%; margin-top: 8px; top: 100%;';
            input.parentElement.style.position = 'relative';
            input.parentElement.appendChild(autocompleteContainer);
            return autocompleteContainer;
        }
        
        // Obtener sugerencias
        async function obtenerSugerencias(query) {
            if (query.length < 2) return [];
            
            try {
                const response = await fetch(`/api/buscar-productos/?q=${encodeURIComponent(query)}`);
                if (response.ok) {
                    const data = await response.json();
                    return data.productos || [];
                }
            } catch (error) {
                console.error('Error al obtener sugerencias:', error);
            }
            return [];
        }
        
        // Mostrar sugerencias
        function mostrarSugerencias(sugerencias) {
            const container = crearAutocompleteContainer();
            
            if (sugerencias.length === 0) {
                container.style.display = 'none';
                return;
            }
            
            container.innerHTML = '';
            sugerencias.slice(0, 8).forEach(producto => {
                const item = document.createElement('div');
                item.className = 'autocomplete-item p-2 border-bottom cursor-pointer';
                item.style.cssText = 'cursor: pointer; transition: background 0.2s;';
                item.innerHTML = `
                    <div class="d-flex justify-content-between align-items-center">
                        <div>
                            <strong data-nombre></strong>
                            ${producto.sku ? '<br><small class="text-muted" data-sku></small>' : ''}
                        </div>
                        <div class="text-end">
                            <strong>$${producto.precio.toLocaleString()}</strong>
                            ${producto.stock > 0 ? 
                                `<span class="badge bg-success ms-2">${producto.stock} u.</span>` : 
                                `<span class="badge bg-danger ms-2">Sin stock</span>`}
                        </div>
                    </div>
                `;
                
                item.querySelector("[data-nombre]").textContent = producto.nombre;
                const sku = item.querySelector("[data-sku]");
                if (sku) sku.textContent = "SKU: " + producto.sku;

                item.addEventListener('mouseenter', () => {
                    item.style.backgroundColor = '#f8f9fa';
                });
                item.addEventListener('mouseleave', () => {
                    item.style.backgroundColor = '';
                });
                
                item.addEventListener('click', () => {
                    input.value = producto.nombre;
                    container.style.display = 'none';
                    // Disparar búsqueda si hay un formulario
                    const form = input.closest('form');
                    if (form) {
                        form.requestSubmit();
                    }
                });
                
                container.appendChild(item);
            });
            
            container.style.display = 'block';
        }
        
        // Evento de input
        input.addEventListener('input', function() {
            const query = this.value.trim();
            
            clearTimeout(timeoutId);
            
            if (query.length < 2) {
                if (autocompleteContainer) autocompleteContainer.style.display = 'none';
                return;
            }
            
            timeoutId = setTimeout(async () => {
                const sugerencias = await obtenerSugerencias(query);
                mostrarSugerencias(sugerencias);
            }, 300);
        });
        
        // Ocultar al hacer clic fuera
        document.addEventListener('click', function(e) {
            if (!input.contains(e.target) && (!autocompleteContainer || !autocompleteContainer.contains(e.target))) {
                if (autocompleteContainer) autocompleteContainer.style.display = 'none';
            }
        });
        
        // Navegación con teclado en autocompletado
        input.addEventListener('keydown', function(e) {
            if (!autocompleteContainer || autocompleteContainer.style.display === 'none') return;
            
            const items = autocompleteContainer.querySelectorAll('.autocomplete-item');
            const currentIndex = Array.from(items).findIndex(item => item.classList.contains('autocomplete-activo'));
            
            if (e.key === 'ArrowDown') {
                e.preventDefault();
                const nextIndex = currentIndex < items.length - 1 ? currentIndex + 1 : 0;
                items.forEach((item, idx) => {
                    item.classList.toggle('autocomplete-activo', idx === nextIndex);
                });
            } else if (e.key === 'ArrowUp') {
                e.preventDefault();
                const prevIndex = currentIndex > 0 ? currentIndex - 1 : items.length - 1;
                items.forEach((item, idx) => {
                    item.classList.toggle('autocomplete-activo', idx === prevIndex);
                });
            } else if (e.key === 'Enter' && currentIndex >= 0) {
                e.preventDefault();
                items[currentIndex].click();
            }
        });
    });
}

// ===== LAZY LOADING DE IMÁGENES =====
function initLazyLoading() {
    if ('IntersectionObserver' in window) {
        const imageObserver = new IntersectionObserver((entries, observer) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    const img = entry.target;
                    if (img.dataset.src) {
                        img.src = img.dataset.src;
                        img.classList.remove('lazy');
                        img.classList.add('loaded');
                        observer.unobserve(img);
                    }
                }
            });
        }, {
            rootMargin: '50px'
        });
        
        document.querySelectorAll('img.lazy, img[data-src]').forEach(img => {
            imageObserver.observe(img);
        });
    } else {
        // Fallback para navegadores antiguos
        document.querySelectorAll('img[data-src]').forEach(img => {
            img.src = img.dataset.src;
        });
    }
}

// ===== PAGINACIÓN EFICIENTE (MEJORADA) =====
function initInfiniteScroll() {
    // Solo activar si el usuario prefiere scroll infinito
    const preferInfiniteScroll = stockexPreferences.get('preferInfiniteScroll') === 'true';
    if (!preferInfiniteScroll) return;
    
    const paginationContainer = document.querySelector('.pagination');
    if (!paginationContainer) return;
    
    const nextLink = paginationContainer.querySelector('a[href*="page="]');
    if (!nextLink) return;
    
    let loading = false;
    
    const observer = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting && !loading && nextLink.href) {
                loading = true;
                nextLink.click(); // Simular click para cargar siguiente página
                loading = false;
            }
        });
    }, {
        rootMargin: '300px'
    });
    
    // Observar el último elemento de la lista
    const productGrid = document.querySelector('.row.g-3, .product-grid');
    if (productGrid && productGrid.children.length > 0) {
        const lastItem = productGrid.lastElementChild;
        if (lastItem) observer.observe(lastItem);
    }
}

document.addEventListener('DOMContentLoaded', () => {
    initAutocompletado();
    initLazyLoading();
    initInfiniteScroll();
    document.querySelectorAll('img[data-producto-imagen]').forEach(imagen => {
        const mostrarAlternativa = () => {
            imagen.hidden = true;
            imagen.nextElementSibling.hidden = false;
        };
        imagen.addEventListener('error', mostrarAlternativa, {once: true});
        if (imagen.complete && imagen.naturalWidth === 0) mostrarAlternativa();
    });
});

document.addEventListener('shown.bs.modal', evento => {
    evento.target.querySelector('[data-foco-seguro]')?.focus();
});

const scriptMejoras = document.currentScript;
if (document.querySelector('[data-rango-fechas], [data-reporte-programado], [data-linea-factura], [data-validar-texto], [data-validar-numeros]')) {
    import(new URL('./validacion-formularios.js?v=stk10e4c', scriptMejoras.src));
}

function stockexConfirmar({titulo, detalle, accion, resumen = '', peligro = false, origen = document.activeElement}) {
    const dialogo = document.getElementById('stockex-confirmacion-accion');
    const pendiente = () => document.body.hasAttribute('data-stockex-sesion-pendiente');
    if (!dialogo || dialogo.open || pendiente()) return Promise.resolve(false);
    dialogo.querySelector('h2').textContent = titulo;
    dialogo.querySelector('#stockex-confirmacion-detalle').textContent = detalle;
    const contexto = dialogo.querySelector('#stockex-confirmacion-resumen');
    contexto.textContent = resumen;
    contexto.hidden = !resumen;
    const aceptar = dialogo.querySelector('[data-aceptar]');
    aceptar.classList.toggle('btn-danger', peligro);
    aceptar.classList.toggle('btn-primary', !peligro);
    aceptar.querySelector('i').hidden = !peligro;
    aceptar.querySelector('span').textContent = accion;
    dialogo.returnValue = '';
    dialogo.showModal();
    return new Promise(resolve => {
        dialogo.addEventListener('close', () => {
            origen?.focus({preventScroll: true});
            resolve(dialogo.returnValue === 'confirmar' && !pendiente());
        }, {once: true});
    });
}

function requiereConfirmacion(formulario, datos) {
    if (!datos.confirmar) return false;
    if (datos.confirmarCambios) {
        return datos.confirmarCambios.split(' ').some(nombre => {
            const campo = formulario.elements.namedItem(nombre);
            const original = formulario.getAttribute(`data-valor-${nombre}`) ?? campo.defaultValue;
            if (campo.type === 'checkbox') return campo.checked !== (original === undefined ? campo.defaultChecked : original === 'true');
            if (campo.type === 'number' && original && campo.value) return Number(campo.value) !== Number(original);
            return campo.value !== original;
        });
    }
    if (datos.confirmarValor) {
        const [nombre, ...valores] = datos.confirmarValor.split(' ');
        const campo = formulario.elements.namedItem(nombre);
        return campo && valores.includes(campo.type === 'checkbox' ? String(campo.checked) : campo.value);
    }
    return true;
}

function resumenConfirmacion(formulario, datos) {
    if (!datos.confirmarCampos) return '';
    return datos.confirmarCampos.split(' ').map(nombre => {
        const campo = formulario.elements.namedItem(nombre);
        if (!campo) return '';
        const etiqueta = campo.labels?.[0]?.textContent.trim().replace(/\s+/g, ' ').replace(/ \(obligatorio\)$/, '');
        const valor = campo.type === 'checkbox' ? (campo.checked ? 'Sí' : 'No')
            : campo.selectedOptions?.[0]?.textContent.trim() || campo.value || 'Sin valor';
        return etiqueta ? `${etiqueta} · ${valor}` : valor;
    }).filter(Boolean).join(' / ');
}

const confirmacionesStockex = new WeakSet();
document.addEventListener('submit', async evento => {
    const formulario = evento.target;
    const boton = evento.submitter;
    const datos = boton?.dataset.confirmar ? boton.dataset : formulario.dataset;
    if (evento.defaultPrevented || confirmacionesStockex.has(formulario) || !requiereConfirmacion(formulario, datos)) return;
    evento.preventDefault();
    evento.stopPropagation();
    const aceptada = await stockexConfirmar({
        titulo: datos.confirmar, detalle: datos.consecuencia, accion: datos.accionConfirmacion || datos.confirmar,
        resumen: resumenConfirmacion(formulario, datos), peligro: 'confirmarPeligro' in datos, origen: boton || document.activeElement,
    });
    if (!aceptada || !formulario.isConnected || (boton && (boton.form !== formulario || boton.disabled))) return;
    confirmacionesStockex.add(formulario);
    try {
        formulario.requestSubmit(boton || undefined);
    } finally {
        confirmacionesStockex.delete(formulario);
    }
}, true);

const borradoresStockex = new WeakMap();
function datosBorradorStockex(formulario) {
    return JSON.stringify([...new FormData(formulario)].filter(([clave]) => clave !== 'csrfmiddlewaretoken')
        .map(([clave, valor]) => [clave, valor instanceof File ? [valor.name, valor.size, valor.name ? valor.lastModified : 0] : valor]));
}

function protegerBorradorStockex(formulario, pendiente, confirmarSalida) {
    if (!pendiente) {
        const inicial = datosBorradorStockex(formulario);
        pendiente = () => inicial !== datosBorradorStockex(formulario);
    }
    borradoresStockex.set(formulario, {pendiente, confirmarSalida});
}

function cambiosPendientesStockex() {
    return [...document.querySelectorAll('form[data-proteger-cambios]')]
        .map(formulario => borradoresStockex.get(formulario)).filter(borrador => borrador?.pendiente());
}

async function confirmarSalidaStockex(destino, origen, opciones) {
    if (await stockexConfirmar({
        titulo: 'Descartar cambios',
        detalle: 'Si sales, se perderán los cambios sin guardar. Los intentos de envío guardados se podrán recuperar.',
        accion: 'Descartar cambios', peligro: true, origen,
    })) {
        cambiosPendientesStockex().forEach(borrador => borrador.confirmarSalida?.());
        stockexNavegar(destino, opciones);
    }
}

document.addEventListener('DOMContentLoaded', () => {
    for (const formulario of document.querySelectorAll('form[data-proteger-cambios]')) {
        if (!borradoresStockex.has(formulario)) protegerBorradorStockex(formulario);
    }
});

document.addEventListener('click', evento => {
    const enlace = evento.target.closest('a[href]');
    if (evento.defaultPrevented || !enlace || evento.button !== 0 || evento.ctrlKey || evento.metaKey
        || evento.shiftKey || evento.altKey || enlace.matches('[download], [data-bs-toggle]')
        || (enlace.target && enlace.target !== '_self')) return;
    const destino = new URL(enlace.href);
    if (destino.origin !== location.origin || destino.pathname === location.pathname && destino.search === location.search) return;
    if (!cambiosPendientesStockex().length) return;
    evento.preventDefault();
    if (enlace.hasAttribute('data-consulta-operativa') && typeof stockexConsultarOperacion === 'function') {
        stockexConsultarOperacion(destino, enlace);
    } else {
        confirmarSalidaStockex(destino, enlace);
    }
});

// Los formularios HTML conservan el nombre y el valor del botón que se envía.
const enviosStockex = new Map();
document.addEventListener('submit', evento => {
    if (evento.defaultPrevented) return;
    const formulario = evento.target;
    if (enviosStockex.has(formulario)) {
        evento.preventDefault();
        return;
    }
    const boton = evento.submitter;
    const etiqueta = boton?.dataset.procesando || formulario.dataset.procesando;
    if (!boton || !etiqueta) return;

    const contenido = [...boton.childNodes];
    boton.setAttribute('aria-disabled', 'true');
    boton.textContent = etiqueta;
    const aviso = document.getElementById(formulario.dataset.avisoProcesando);
    if (aviso) {
        aviso.hidden = false;
        aviso.querySelector('[data-aviso-texto]').textContent = etiqueta;
    }
    enviosStockex.set(formulario, () => {
        boton.removeAttribute('aria-disabled');
        boton.replaceChildren(...contenido);
        if (aviso) aviso.hidden = true;
    });
});

window.addEventListener('pageshow', evento => {
    if (!evento.persisted) return;
    enviosStockex.forEach(restaurar => restaurar());
    enviosStockex.clear();
});
