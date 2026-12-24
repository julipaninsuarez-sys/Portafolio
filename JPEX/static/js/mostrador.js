/* Vender en el local: agrega y quita renglones, sin tope. Django los espera numerados de corrido: form-0, form-1... */
(function () {
    const lista = document.getElementById('renglones');
    if (!lista) return;
    const total = document.getElementById('id_form-TOTAL_FORMS');
    const vacio = document.getElementById('renglonVacio');

    function numerar() {
        [...lista.children].forEach((renglon, n) => {
            renglon.querySelectorAll('[name], [id], [for]').forEach(el => {
                ['name', 'id', 'for'].forEach(a => {
                    if (el.hasAttribute(a)) el.setAttribute(a, el.getAttribute(a).replace(/form-(\d+|__prefix__)-/, `form-${n}-`));
                });
            });
        });
        total.value = lista.children.length;
        lista.querySelectorAll('[data-quitar]').forEach(b => { b.disabled = lista.children.length === 1; });
    }

    document.getElementById('agregarRenglon').addEventListener('click', () => {
        lista.append(vacio.content.cloneNode(true));
        numerar();
        lista.lastElementChild.querySelector('select').focus();
    });
    lista.addEventListener('click', e => {
        const boton = e.target.closest('[data-quitar]');
        if (!boton) return;
        boton.closest('[data-renglon]').remove();
        numerar();
    });
    numerar();
})();
