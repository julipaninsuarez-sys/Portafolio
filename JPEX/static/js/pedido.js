/* La página "Tu pedido": muestra el carrito, estima el descuento y manda las prendas al servidor. */
(function () {
    const form = document.getElementById('pedidoForm');
    if (!form) return;
    const lista = document.getElementById('pedidoItems');
    const direccion = document.getElementById('campo-direccion');
    let ultimo = null;

    function resumen() {
        if (!ultimo) return;
        const { cart, total, fila, pesos } = ultimo;
        lista.innerHTML = cart.length ? cart.map(fila).join('') : '<p class="text-muted py-4 mb-0">Tu carrito está vacío.</p>';
        const pct = form.elements.forma_pago.value === 'transferencia' ? Number(form.dataset.descuento) : 0;
        document.getElementById('pedidoDescuento').textContent = pct ? `- $${pesos(total * pct / 100)}` : '$0';
        document.getElementById('pedidoTotal').textContent = `$${pesos(Math.round(total * (100 - pct) / 100))}`;
        document.getElementById('pedidoEnviar').disabled = !cart.length;
        form.elements.carrito.value = JSON.stringify(cart.map(i => ({ id: i.id, size: i.size, color: i.color, qty: i.qty })));
    }

    function entrega() {
        direccion.hidden = form.elements.entrega.value !== 'envio';
    }

    document.addEventListener('jpex:carrito', e => { ultimo = e.detail; resumen(); });
    form.elements.forma_pago.addEventListener('change', resumen);
    form.elements.entrega.addEventListener('change', entrega);
    form.addEventListener('submit', () => { resumen(); document.getElementById('pedidoEnviar').disabled = true; });
    window.addEventListener('pageshow', resumen);
    entrega();
})();
