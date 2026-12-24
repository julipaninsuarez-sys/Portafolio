/* Buscador en vivo. Todo lo que viene del servidor o del teclado se escapa antes de mostrarlo. */
window.jpexEscapar = function (texto) {
    const div = document.createElement('div');
    div.textContent = texto == null ? '' : String(texto);
    return div.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
};

(function () {
    const input = document.getElementById('jpexLiveSearchInput');
    const caja = document.getElementById('jpexLiveSearchResults');
    if (!input || !caja) return;
    const esc = window.jpexEscapar;
    let espera = null;
    let pedido = null;

    function cerrar() {
        caja.classList.add('d-none');
        caja.innerHTML = '';
    }

    function aviso(texto) {
        caja.innerHTML = `<div class="p-3 text-muted small text-center">${esc(texto)}</div>`;
        caja.classList.remove('d-none');
    }

    function fila(item) {
        const foto = item.image_url
            ? `<img src="${esc(item.image_url)}" alt="" style="width: 48px; height: 48px; object-fit: contain; background: #fff;" class="border me-3 p-1">`
            : '<div style="width: 48px; height: 48px;" class="border me-3 d-flex align-items-center justify-content-center small text-muted">—</div>';
        return `
            <div class="d-flex align-items-center justify-content-between p-2 border-bottom">
                <a href="${esc(item.detail_url)}" class="d-flex align-items-center text-decoration-none">
                    ${foto}
                    <span>
                        <span class="d-block fw-bold small text-uppercase text-dark">${esc(item.name)}</span>
                        <span class="d-block text-muted small">$${Number(item.price).toLocaleString('es-AR')}</span>
                    </span>
                </a>
                <a href="${esc(item.lab_url)}" class="btn btn-dark btn-sm rounded-0 px-2 py-1" style="font-size: 0.72rem;">Probar IA</a>
            </div>`;
    }

    function buscar(texto) {
        if (pedido) pedido.abort();
        pedido = new AbortController();
        fetch(`${input.dataset.url}?q=${encodeURIComponent(texto)}`, { signal: pedido.signal })
            .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
            .then(data => {
                if (!data.results.length) return aviso(`No encontramos prendas con "${texto}"`);
                caja.innerHTML = data.results.map(fila).join('');
                caja.classList.remove('d-none');
            })
            .catch(err => { if (err.name !== 'AbortError') aviso('No pudimos buscar. Probá de nuevo.'); });
    }

    input.addEventListener('input', function () {
        const texto = this.value.trim();
        clearTimeout(espera);
        if (texto.length < 2) return cerrar();
        espera = setTimeout(() => buscar(texto), 250);  // espera a que se deje de escribir
    });
    input.addEventListener('keydown', e => { if (e.key === 'Escape') cerrar(); });
    document.addEventListener('click', e => { if (!input.contains(e.target) && !caja.contains(e.target)) cerrar(); });
})();
