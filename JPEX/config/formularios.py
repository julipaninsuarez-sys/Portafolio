"""Ayudas chicas que comparten los formularios y las vistas de todas las apps."""
from django import forms
from django.contrib import messages


def poner_clases(form):
    """Les pone a los campos las clases de Bootstrap."""
    for campo in form.fields.values():
        w = campo.widget
        if isinstance(w, forms.CheckboxInput):
            w.attrs.setdefault("class", "form-check-input")
        elif isinstance(w, forms.Select):
            w.attrs.setdefault("class", "form-select")
        elif not isinstance(w, (forms.CheckboxSelectMultiple, forms.RadioSelect, forms.HiddenInput)):
            w.attrs.setdefault("class", "form-control")


def mostrar_errores(request, error):
    """Pasa cada mensaje de un ValidationError a messages.error."""
    for mensaje in error.messages:
        messages.error(request, mensaje)


def en_pesos(monto):
    """24000 → $ 24.000"""
    signo = "-" if monto < 0 else ""
    return f"{signo}$ {abs(monto):,.0f}".replace(",", ".")
