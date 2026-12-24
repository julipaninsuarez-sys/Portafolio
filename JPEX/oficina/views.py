"""Vistas del Dueño. Las cuentas están en numeros.py y las reglas en servicios.py y en los modelos."""
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from config.formularios import mostrar_errores
from config.permisos import solo_duenio
from pedidos.models import Cupon, Opinion

from . import numeros as cuentas
from . import servicios
from .forms import AccesoClaveForm, AccesoNuevoForm, CuponForm, EmpleadoForm, GastoForm, RangoForm
from .models import Empleado, Gasto, RegistroCambio


def _formulario(request, form, titulo, boton, volver, ayuda=""):
    return render(request, "formulario.html", {
        "form": form, "titulo": titulo, "texto_boton": boton, "url_volver": volver, "ayuda": ayuda})


@solo_duenio
@require_GET
def numeros(request):
    form = RangoForm(request.GET or None)
    desde, hasta = form.rango()
    return render(request, "oficina/numeros.html", {
        "form": form, "desde": desde, "hasta": hasta,
        "resumen": cuentas.resumen(desde, hasta), "atajos": cuentas.atajos(desde, hasta),
    })


# ---------------------------------------------------------------- gastos

@solo_duenio
@require_GET
def listar_gastos(request):
    form = RangoForm(request.GET or None)
    desde, hasta = form.rango()
    gastos = Gasto.objects.filter(fecha__range=(desde, hasta)).select_related("categoria")
    return render(request, "oficina/gastos.html", {
        "form": form, "atajos": cuentas.atajos(desde, hasta),
        "page_obj": Paginator(gastos, 20).get_page(request.GET.get("page")),
        "total": gastos.filter(anulado=False).aggregate(s=Sum("monto"))["s"] or 0,
    })


@solo_duenio
def cargar_gasto(request, pk=None):
    """Alta o edición de un gasto."""
    gasto = get_object_or_404(Gasto, pk=pk, anulado=False) if pk else None
    form = GastoForm(request.POST or None, instance=gasto)
    if request.method == "POST" and form.is_valid():
        messages.success(request, f"Listo, se guardó el gasto: {form.save()}.")
        return redirect("oficina:gastos")
    return _formulario(request, form, "Editar gasto" if pk else "Nuevo gasto", "Guardar gasto", reverse("oficina:gastos"))


@solo_duenio
def anular_gasto(request, pk):
    gasto = get_object_or_404(Gasto.objects.select_related("categoria"), pk=pk, anulado=False)
    if request.method == "POST":
        gasto.anulado = True
        gasto.save(update_fields=["anulado"])
        messages.success(request, "Listo, el gasto quedó anulado y ya no suma.")
        return redirect("oficina:gastos")
    return render(request, "confirmar_accion.html", {
        "titulo": "¿Anular el gasto?", "objeto": gasto, "texto_boton": "Sí, anularlo",
        "mensaje": "Deja de sumar en los números, pero queda a la vista como anulado.",
        "url_volver": reverse("oficina:gastos")})


# ---------------------------------------------------------------- empleados

@solo_duenio
@require_GET
def listar_empleados(request):
    activos = Empleado.objects.filter(activo=True).select_related("usuario")
    return render(request, "oficina/empleados.html", {
        "empleados": activos, "bajas": Empleado.objects.filter(activo=False),
        "total": activos.aggregate(s=Sum("sueldo"))["s"] or 0})


@solo_duenio
@require_GET
def detalle_empleado(request, pk):
    empleado = get_object_or_404(Empleado.objects.select_related("usuario"), pk=pk)
    return render(request, "oficina/empleado.html", {
        "empleado": empleado, "es_uno_mismo": empleado.usuario_id == request.user.pk,
        "puede_entrar": empleado.activo and empleado.puesto in Empleado.CON_ACCESO})


@solo_duenio
def cargar_empleado(request, pk=None):
    """Alta o edición. Si cambia el puesto, cambia a qué puede entrar."""
    empleado = get_object_or_404(Empleado.objects.select_related("usuario"), pk=pk) if pk else None
    form = EmpleadoForm(request.POST or None, instance=empleado,
                        es_uno_mismo=bool(empleado and empleado.usuario_id == request.user.pk))
    if request.method == "POST" and form.is_valid():
        empleado = form.save()
        servicios.sincronizar_acceso(empleado)
        messages.success(request, f"Listo, se guardaron los datos de {empleado.nombre}.")
        return redirect(empleado)
    return _formulario(request, form, "Editar empleado" if pk else "Nuevo empleado", "Guardar",
                       empleado.get_absolute_url() if pk else reverse("oficina:empleados"))


@solo_duenio
def dar_acceso(request, pk):
    """Crea el usuario, o cambia la clave de quien ya lo tiene."""
    empleado = get_object_or_404(Empleado.objects.select_related("usuario"), pk=pk)
    usuario = empleado.usuario
    if not empleado.activo or empleado.puesto not in Empleado.CON_ACCESO:
        messages.error(request, "Solo quienes trabajan hoy como Dueño o Recepción pueden entrar al sistema.")
        return redirect(empleado)
    form = AccesoClaveForm(usuario, request.POST or None) if usuario else AccesoNuevoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if usuario:
            form.save()
            if usuario.pk == request.user.pk:
                update_session_auth_hash(request, usuario)  # que no se le cierre la sesión
        else:
            servicios.crear_acceso(empleado, form)
        messages.success(request, f"Listo, {empleado.nombre} ya puede entrar con esa clave.")
        return redirect(empleado)
    return _formulario(request, form, "Cambiar la clave" if usuario else "Dar acceso", "Guardar",
                       empleado.get_absolute_url(), empleado.nombre)


@solo_duenio
def cambiar_estado_empleado(request, pk):
    empleado = get_object_or_404(Empleado.objects.select_related("usuario"), pk=pk)
    if request.method == "POST":
        try:
            servicios.cambiar_estado(empleado, request.user)
        except ValidationError as error:
            mostrar_errores(request, error)
        else:
            messages.success(request, f"Listo, {empleado.nombre} {'volvió a trabajar' if empleado.activo else 'quedó de baja'}.")
        return redirect(empleado)
    return render(request, "confirmar_accion.html", {
        "titulo": "¿Dar de baja?" if empleado.activo else "¿Vuelve a trabajar?", "objeto": empleado,
        "mensaje": "Ya no va a poder entrar al sistema. Sus datos se conservan." if empleado.activo else "Recupera el acceso que tenía.",
        "texto_boton": "Sí, dar de baja" if empleado.activo else "Sí, reactivar",
        "clase_boton": "btn-danger" if empleado.activo else "btn-dark", "url_volver": empleado.get_absolute_url()})


# ---------------------------------------------------------------- cupones, opiniones e historial

@solo_duenio
def cupones(request):
    form = CuponForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        messages.success(request, f"Listo, ya se puede usar {form.save().codigo}.")
        return redirect("oficina:cupones")
    return render(request, "oficina/cupones.html", {"form": form, "cupones": Cupon.objects.all()})


@solo_duenio
@require_POST
def cambiar_cupon(request, pk):
    cupon = get_object_or_404(Cupon, pk=pk)
    cupon.activo = not cupon.activo
    cupon.save(update_fields=["activo"])
    messages.success(request, f"Listo, {cupon.codigo} quedó {'activo' if cupon.activo else 'apagado'}.")
    return redirect("oficina:cupones")


@solo_duenio
@require_GET
def opiniones(request):
    todas = Opinion.objects.select_related("producto", "item__pedido", "item__variante__size").order_by("publicada", "-creada")
    return render(request, "oficina/opiniones.html", {"page_obj": Paginator(todas, 15).get_page(request.GET.get("page"))})


@solo_duenio
@require_POST
def cambiar_opinion(request, pk):
    opinion = get_object_or_404(Opinion, pk=pk)
    opinion.publicada = not opinion.publicada
    opinion.save(update_fields=["publicada"])
    messages.success(request, "Listo, la opinión " + ("ya se ve en la tienda." if opinion.publicada else "dejó de verse."))
    return redirect("oficina:opiniones")


@solo_duenio
@require_GET
def historial(request):
    q = request.GET.get("q", "").strip()[:60]
    registros = RegistroCambio.objects.all()
    if q:
        registros = registros.filter(objeto__icontains=q) | registros.filter(quien__icontains=q)
    return render(request, "oficina/historial.html", {"q": q, "page_obj": Paginator(registros, 30).get_page(request.GET.get("page"))})
