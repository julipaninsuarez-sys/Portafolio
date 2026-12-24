/* Favoritos: se guardan en el navegador, sin cuenta. */
(function () {
    const CLAVE = 'jpex_favoritos';

    function leer() {
        try {
            const datos = JSON.parse(localStorage.getItem(CLAVE));
            return Array.isArray(datos) ? datos.map(Number).filter(Number.isInteger) : [];
        } catch (e) {
            return [];
        }
    }

    function dibujar() {
        const favoritos = leer();
        document.querySelectorAll('.js-favoritos-cuenta').forEach(el => { el.textContent = favoritos.length || ''; });
        document.querySelectorAll('.jpx-fav').forEach(b => {
            const si = favoritos.includes(Number(b.dataset.id));
            b.setAttribute('aria-pressed', String(si));
            b.firstElementChild.textContent = si ? '♥' : '♡';
        });
    }

    document.addEventListener('click', e => {
        const boton = e.target.closest('.jpx-fav');
        if (!boton) return;
        const id = Number(boton.dataset.id);
        const antes = leer();
        localStorage.setItem(CLAVE, JSON.stringify(antes.includes(id) ? antes.filter(i => i !== id) : [...antes, id]));
        dibujar();
    });

    // La página de favoritos le pasa al servidor los números guardados
    const pagina = document.querySelector('[data-favoritos]');
    if (pagina) {
        const ids = leer().join(',');
        if (ids !== pagina.dataset.favoritos) location.replace(`${location.pathname}?ids=${ids}`);
    }
    dibujar();
})();
