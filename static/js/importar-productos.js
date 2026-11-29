(() => {
    const formulario = document.querySelector('#importacion-formulario');
    const procesando = document.querySelector('#importacion-procesando');
    const error = document.querySelector('#importacion-error');
    const incierta = document.querySelector('#importacion-incierta');
    const verificar = document.querySelector('#importacion-verificar');
    let confirmando = false;

    formulario.addEventListener('submit', async evento => {
        if (confirmando) {
            evento.preventDefault();
            return;
        }
        const boton = evento.submitter;
        if (boton?.value !== 'confirmar') return;

        evento.preventDefault();
        const datos = new FormData(formulario, boton);
        confirmando = true;
        const controles = [...formulario.elements].filter(control => !control.disabled);
        controles.forEach(control => { control.disabled = true; });
        const etiqueta = boton.textContent;
        boton.textContent = 'Importando productos…';
        error.hidden = true;
        procesando.hidden = false;
        procesando.querySelector('[data-aviso-texto]').textContent =
            'Estamos importando los productos. Espera la confirmación antes de volver a la lista.';

        let fallo;
        let nuevaVistaPrevia = false;
        try {
            const respuesta = await fetch(formulario.action, {
                method: 'POST',
                body: datos,
                headers: {Accept: 'application/json'},
                signal: AbortSignal.timeout(120_000),
                redirect: 'manual',
            });
            if (respuesta.type === 'opaqueredirect') {
                fallo = 'La sesión terminó. Vuelve a iniciar sesión y genera una vista previa nueva antes de importar.';
                nuevaVistaPrevia = true;
            } else if (respuesta.status === 403) {
                fallo = 'La solicitud fue rechazada. Vuelve a iniciar sesión y genera una vista previa nueva. Si el problema continúa, pide acceso a un administrador.';
                nuevaVistaPrevia = true;
            } else {
                const resultado = await respuesta.json();
                if (respuesta.ok && resultado.comprobante) {
                    window.location.replace(resultado.comprobante);
                    return;
                }
                if ([400, 409].includes(respuesta.status)) fallo = resultado.error;
                nuevaVistaPrevia = respuesta.status === 409;
            }
        } catch {
            // Una respuesta perdida no determina si Django guardó los productos.
        }

        procesando.hidden = true;
        if (fallo) {
            controles.forEach(control => { control.disabled = false; });
            boton.disabled = nuevaVistaPrevia;
            boton.textContent = etiqueta;
            error.hidden = false;
            error.querySelector('[data-aviso-texto]').textContent = fallo;
            confirmando = false;
            formulario.elements.archivo.focus();
            return;
        }
        formulario.hidden = true;
        incierta.hidden = false;
        verificar.hidden = false;
        verificar.querySelector('a').focus();
    });
})();
