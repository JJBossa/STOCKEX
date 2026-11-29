const vistaPrevia = document.getElementById("bienvenida-vista-previa");
const previsualizar = document.getElementById("bienvenida-previsualizar");
const campoMensaje = document.getElementById("id_mensaje_bienvenida");
const mensajePrevio = vistaPrevia.querySelector("[data-mensaje-bienvenida]");
const saludoPredeterminado = mensajePrevio.textContent;

previsualizar.hidden = false;
previsualizar.addEventListener("click", () => {
    mensajePrevio.textContent = campoMensaje.value.trim() || saludoPredeterminado;
    vistaPrevia.showModal();
});
