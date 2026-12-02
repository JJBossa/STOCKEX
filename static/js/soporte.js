(() => {
    const dialogo = document.querySelector('#stockex-soporte-dialogo');
    const cuerpo = dialogo?.querySelector('[data-soporte-cuerpo]');
    const limiteFoto = 5 * 1024 * 1024;
    const maxFotos = 3;
    const tiposFoto = ['image/jpeg', 'image/png', 'image/webp'];
    let disparador;
    let cargando = false;

    function preparar(form, confirmar) {
        const aviso = form.querySelector('[data-soporte-aviso]');
        const estado = form.querySelector('[data-soporte-estado]');
        const sinFotos = form.querySelector('[data-soporte-sin-fotos]');
        const galeria = form.querySelector('[data-soporte-previas]');
        const entradas = [...form.querySelectorAll('[data-soporte-fotos]')];
        const botones = [...form.querySelectorAll('button[type="submit"]')];
        const camposError = [...form.querySelectorAll('[data-soporte-error]')];
        let ocupada = false;
        let vistas = [];

        function mostrar(mensaje, errores = {}) {
            const generales = [...(errores.envio || []), ...(errores.__all__ || [])];
            aviso.textContent = [mensaje, ...generales].filter(Boolean).join(' ');
            aviso.hidden = !aviso.textContent;
            let primero;
            for (const campo of camposError) {
                const nombre = campo.dataset.soporteError;
                const entrada = form.elements.namedItem(nombre);
                campo.textContent = (errores[nombre] || []).join(' ');
                campo.hidden = !campo.textContent;
                if (campo.hidden) {
                    entrada.removeAttribute('aria-invalid');
                    entrada.removeAttribute('aria-describedby');
                    entrada.classList.remove('is-invalid');
                } else {
                    entrada.setAttribute('aria-invalid', 'true');
                    entrada.setAttribute('aria-describedby', campo.id);
                    entrada.classList.add('is-invalid');
                    primero ??= entrada;
                }
            }
            if (primero || !aviso.hidden) (primero || aviso).focus();
        }

        function descartarVistas() {
            for (const vista of vistas) URL.revokeObjectURL(vista);
            vistas = [];
        }

        function actualizarFotos() {
            const fotos = entradas.flatMap(entrada => [...entrada.files].map((archivo, indice) => ({entrada, archivo, indice})));
            let mensaje = '';
            if (fotos.length > maxFotos || fotos.some(({archivo}) => archivo.size > limiteFoto)) {
                mensaje = 'Selecciona hasta 3 imágenes de 5 MiB cada una.';
            } else if (fotos.some(({archivo}) => archivo.type && !tiposFoto.includes(archivo.type))) {
                mensaje = 'Selecciona imágenes JPEG, PNG o WebP.';
            }
            entradas[0].setCustomValidity(mensaje);
            if (mensaje) sinFotos.hidden = false;
            estado.textContent = mensaje || `${fotos.length} fotografías seleccionadas.`;
            descartarVistas();
            galeria.replaceChildren();
            for (const [i, {entrada, archivo, indice}] of fotos.slice(0, maxFotos).entries()) {
                const posicion = i + 1;
                const item = document.createElement('li');
                item.className = 'border rounded p-2 d-flex flex-column align-items-center gap-1';
                if (archivo.size <= limiteFoto && (!archivo.type || tiposFoto.includes(archivo.type))) {
                    const vista = URL.createObjectURL(archivo);
                    vistas.push(vista);
                    const imagen = document.createElement('img');
                    imagen.className = 'object-fit-contain rounded';
                    imagen.width = 96;
                    imagen.height = 80;
                    imagen.src = vista;
                    imagen.alt = `Vista previa de la fotografía ${posicion}`;
                    item.append(imagen);
                }
                if (typeof DataTransfer === 'function') {
                    const quitar = document.createElement('button');
                    quitar.type = 'button';
                    quitar.className = 'btn btn-sm btn-outline-secondary';
                    quitar.textContent = `Quitar foto ${posicion}`;
                    quitar.addEventListener('click', () => {
                        const seleccion = new DataTransfer();
                        [...entrada.files].forEach((foto, i) => { if (i !== indice) seleccion.items.add(foto); });
                        entrada.files = seleccion.files;
                        actualizarFotos();
                        (galeria.querySelector('button') || entrada).focus();
                    });
                    item.append(quitar);
                }
                galeria.append(item);
            }
        }

        for (const entrada of entradas) entrada.addEventListener('change', actualizarFotos);
        form.addEventListener('submit', async evento => {
            evento.preventDefault();
            if (ocupada) return;
            const enviaSinFotos = evento.submitter === sinFotos;
            if (enviaSinFotos) {
                const base = entradas[0];
                const validacion = base?.validity.customError ? base.validationMessage : '';
                base?.setCustomValidity('');
                const valida = form.reportValidity();
                base?.setCustomValidity(validacion);
                if (!valida) return;
            }
            const datos = new FormData(form);
            if (enviaSinFotos) {
                datos.set('accion', 'sin_fotos');
                datos.delete('fotos');
            }
            ocupada = true;
            for (const boton of botones) boton.disabled = true;
            mostrar('');
            estado.textContent = 'Enviando reporte…';
            try {
                const respuesta = await fetch(form.action, {
                    method: 'POST', body: datos, headers: {Accept: 'application/json'}, redirect: 'error',
                });
                if (respuesta.status === 403) {
                    mostrar('La sesión o los permisos cambiaron. Comprueba tu sesión antes de enviar el reporte.');
                } else if (respuesta.status === 413) {
                    sinFotos.hidden = false;
                    mostrar('La carga es demasiado grande. Selecciona hasta 3 imágenes de 5 MiB cada una.');
                } else {
                    const resultado = await respuesta.json();
                    if (respuesta.ok) {
                        descartarVistas();
                        confirmar(resultado);
                    } else {
                        if (resultado.sin_fotos) sinFotos.hidden = false;
                        mostrar(resultado.mensaje, resultado.errores);
                    }
                }
            } catch {
                mostrar('No pudimos confirmar el envío. Tu texto sigue aquí. Vuelve a intentar sin cambiar las fotografías.');
            } finally {
                ocupada = false;
                estado.textContent = '';
                for (const boton of botones) boton.disabled = false;
            }
        });
    }

    for (const form of document.querySelectorAll('[data-soporte-form]')) {
        preparar(form, ({url}) => location.assign(url));
    }

    if (!dialogo || !window.bootstrap?.Modal) return;
    const modal = bootstrap.Modal.getOrCreateInstance(dialogo);
    dialogo.addEventListener('hidden.bs.modal', () => disparador?.focus());

    function mensajeDialogo(texto, clase, semantica) {
        const aviso = document.createElement('p');
        aviso.className = clase;
        aviso.setAttribute('role', semantica);
        aviso.tabIndex = -1;
        aviso.textContent = texto;
        cuerpo.replaceChildren(aviso);
        aviso.focus();
    }

    for (const enlace of document.querySelectorAll('[data-soporte-abrir]')) {
        enlace.addEventListener('click', async evento => {
            if (evento.button !== 0 || evento.ctrlKey || evento.metaKey || evento.shiftKey || evento.altKey) return;
            evento.preventDefault();
            const menu = enlace.closest('.dropdown-menu');
            const botonMenu = menu?.parentElement.querySelector('[data-bs-toggle="dropdown"]');
            disparador = botonMenu || enlace;
            if (botonMenu) bootstrap.Dropdown.getInstance(botonMenu)?.hide();
            const lateral = enlace.closest('.offcanvas-lg.show');
            if (lateral) {
                disparador = document.getElementById('stockex-nav-toggle');
                const oculta = new Promise(resolve => lateral.addEventListener('hidden.bs.offcanvas', resolve, {once: true}));
                bootstrap.Offcanvas.getInstance(lateral).hide();
                await oculta;
            }
            const anterior = enlace.closest('.modal.show');
            if (anterior) {
                disparador = document.getElementById('btn-ayuda-flotante') || disparador;
                const oculta = new Promise(resolve => anterior.addEventListener('hidden.bs.modal', resolve, {once: true}));
                bootstrap.Modal.getInstance(anterior).hide();
                await oculta;
            }
            modal.show(enlace);
            if (cuerpo.querySelector('form') || cargando) return;
            cargando = true;
            mensajeDialogo('Cargando formulario…', 'text-body-secondary mb-0', 'status');
            const url = new URL(enlace.href);
            url.searchParams.set('modal', '1');
            try {
                const respuesta = await fetch(url, {redirect: 'error'});
                if (!respuesta.ok) throw new Error();
                const html = new DOMParser().parseFromString(await respuesta.text(), 'text/html');
                const formulario = html.querySelector('[data-soporte-form]');
                if (!formulario) throw new Error();
                cuerpo.replaceChildren(formulario);
                protegerBorradorStockex(formulario);
                preparar(formulario, ({id}) => {
                    mensajeDialogo(`Reporte enviado. Identificador ${id}. Puedes seguirlo en Mis reportes.`, 'alert alert-success text-break mb-0', 'status');
                });
                if (dialogo.classList.contains('show')) formulario.querySelector('select').focus();
            } catch {
                mensajeDialogo('No se pudo abrir el formulario. Cierra el diálogo y vuelve a intentar.', 'alert alert-danger mb-0', 'alert');
            } finally {
                cargando = false;
            }
        });
    }
})();
