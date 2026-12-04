from django import forms
from django.core.exceptions import ValidationError

from .models import MensajeContacto


CONTACT_CATEGORIES = (
    ("Problema con un juego", "Problema con un juego"),
    ("Pago o reembolso", "Pago o reembolso"),
    ("Reporte de error", "Reporte de error"),
    ("Apelar sanción", "Apelar sanción"),
    ("Contacto general", "Contacto general"),
)


class ContactoForm(forms.ModelForm):
    acepta_privacidad = forms.BooleanField(
        required=True,
        label="Leí y acepto la Política de privacidad.",
        widget=forms.CheckboxInput(attrs={"class": "rounded border-dark-outline-variant"}),
    )
    category = forms.ChoiceField(
        choices=CONTACT_CATEGORIES,
        required=False,
        label="Tipo de consulta",
        widget=forms.Select(attrs={"class": "form-control arg-field mt-1"}),
    )
    reference = forms.CharField(
        max_length=120,
        required=False,
        label="Juego o ID de pedido (opcional)",
        widget=forms.TextInput(
            attrs={
                "class": "form-control arg-field mt-1",
                "placeholder": "Nombre del juego o número de pedido",
            }
        ),
    )
    subject = forms.CharField(
        max_length=160,
        label="Asunto",
        widget=forms.TextInput(
            attrs={
                "class": "form-control arg-field mt-1",
                "placeholder": "Resumen breve de tu consulta",
            }
        ),
    )

    class Meta:
        model = MensajeContacto
        fields = ("nombre", "email", "mensaje")
        labels = {
            "nombre": "Nombre",
            "email": "Tu correo para responderte",
            "mensaje": "Mensaje",
        }
        widgets = {
            "nombre": forms.TextInput(
                attrs={
                    "class": "form-control arg-field mt-1",
                    "placeholder": "Tu nombre",
                    "autocomplete": "name",
                }
            ),
            "email": forms.EmailInput(
                attrs={
                    "class": "form-control arg-field mt-1",
                    "placeholder": "tu@email.com",
                    "autocomplete": "email",
                }
            ),
            "mensaje": forms.Textarea(
                attrs={
                    "class": "form-control arg-field mt-1",
                    "placeholder": "Contanos en qué podemos ayudarte",
                    "rows": 6,
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_fields(
            ("nombre", "email", "category", "reference", "subject", "mensaje", "acepta_privacidad")
        )

    def clean_nombre(self):
        return self.cleaned_data["nombre"].strip()

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()

    def clean_mensaje(self):
        mensaje = self.cleaned_data["mensaje"].strip()
        if len(mensaje) > 10000:
            raise ValidationError("El mensaje supera el máximo permitido de 10.000 caracteres.")
        return mensaje
