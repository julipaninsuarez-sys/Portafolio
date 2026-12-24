/* Carrito: vive en el navegador (localStorage). Los precios de acá son solo para mostrar:
   al hacer el pedido, el servidor los vuelve a calcular. */
(function () {
    const CLAVE = 'jpex_carrito_v2';
    const MAXIMO = 10;
    const esc = window.jpexEscapar;

    function leer() {
        try {
            const datos = JSON.parse(localStorage.getItem(CLAVE));
            return Array.isArray(datos) ? datos : [];
        } catch (e) {
            return [];
        }
    }

    function guardar(cart) {
        localStorage.setItem(CLAVE, JSON.stringify(cart));
        dibujar();
    }

    const pesos = n => Number(n || 0).toLocaleString('es-AR', { maximumFractionDigits: 0 });
    const total = cart => cart.reduce((suma, i) => suma + i.price * i.qty, 0);

    function agregar(item) {
        const cart = leer();
        const size = (item.size || 'Único').trim();
        const color = (item.color || '').trim();
        const key = `${item.id}_${size}_${color}`;
        const existente = cart.find(i => i.key === key);
        if (existente) {
            existente.qty = Math.min(MAXIMO, existente.qty + (item.qty || 1));
        } else {
            cart.push({ key, id: item.id, name: item.name, price: parseFloat(item.price) || 0, size, color, image: item.image || '', qty: item.qty || 1 });
        }
        guardar(cart);
        const panel = document.getElementById('jpexCartDrawer');
        if (panel && window.bootstrap) bootstrap.Offcanvas.getOrCreateInstance(panel).show();
    }

    function cambiarCantidad(key, delta) {
        const cart = leer();
        const item = cart.find(i => i.key === key);
        if (!item) return;
        item.qty = Math.min(MAXIMO, item.qty + delta);
        guardar(cart.filter(i => i.qty > 0));
    }

    function fila(item) {
        const foto = item.image
            ? `<img src="${esc(item.image)}" alt="" style="width:56px;height:56px;object-fit:contain;background:#fff;" class="border border-dark me-2 p-1">`
            : '<div style="width:56px;height:56px;" class="border me-2 bg-light d-flex align-items-center justify-content-center small fw-bold">JPEX</div>';
        const boton = (delta, texto, nombre) =>
            `<button type="button" class="btn btn-outline-dark btn-sm rounded-0 px-2 py-0" data-key="${esc(item.key)}" data-delta="${delta}" aria-label="${nombre} ${esc(item.name)}">${texto}</button>`;
        return `
            <div class="d-flex align-items-center justify-content-between border-bottom py-3">
                <div class="d-flex align-items-center">
                    ${foto}
                    <div>
                        <div class="fw-bold small text-uppercase">${esc(item.name)}</div>
                        <div class="text-muted" style="font-size: 0.75rem;">
                            Talle: <strong>${esc(item.size)}</strong>${item.color ? ` | Color: <strong>${esc(item.color)}</strong>` : ''}
                        </div>
                        <div class="fw-bold small mt-1">$${pesos(item.price * item.qty)}</div>
                    </div>
                </div>
                <div class="d-flex align-items-center gap-1">
                    ${boton(-1, '-', 'Quitar una')}<span class="px-2 small fw-bold">${Number(item.qty)}</span>${boton(1, '+', 'Agregar una')}
                </div>
            </div>`;
    }

    function dibujar() {
        const cart = leer();
        document.querySelectorAll('.js-carrito-cuenta').forEach(el => { el.textContent = cart.reduce((n, i) => n + i.qty, 0); });
        document.querySelectorAll('.js-carrito-total').forEach(el => { el.textContent = `$${pesos(total(cart))}`; });
        const lista = document.getElementById('jpexCartItemsContainer');
        if (lista) {
            lista.innerHTML = cart.length ? cart.map(fila).join('')
                : '<div class="text-center text-muted py-5 small">Tu carrito está vacío.<br>Agregá prendas desde el catálogo o desde JPEX LAB.</div>';
        }
        const seguir = document.getElementById('jpexCartCheckoutBtn');
        if (seguir) {
            seguir.classList.toggle('disabled', !cart.length);
            seguir.setAttribute('aria-disabled', String(!cart.length));
        }
        document.dispatchEvent(new CustomEvent('jpex:carrito', { detail: { cart, total: total(cart), fila, pesos } }));
    }

    // Los botones + y - se atienden acá, sin código escrito dentro del HTML.
    document.addEventListener('click', e => {
        const boton = e.target.closest('[data-key][data-delta]');
        if (boton) cambiarCantidad(boton.dataset.key, Number(boton.dataset.delta));
    });
    document.getElementById('jpexClearCartBtn')?.addEventListener('click', () => guardar([]));
    window.addEventListener('storage', e => { if (e.key === CLAVE) dibujar(); });

    window.jpexCart = { addItem: agregar, updateQty: cambiarCantidad, clearCart: () => guardar([]), renderCart: dibujar, leer };
    if (document.querySelector('[data-vaciar-carrito]')) guardar([]);  // el pedido ya se hizo
    else dibujar();
})();
