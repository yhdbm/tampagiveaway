from django import forms

from .models import Identity, Item, Message

MAX_IMAGES = 6
MAX_MB = 10


class ProfileFieldsMixin:
    """Añade «nombre» (obligatorio) si la llave aún no lo tiene."""

    def add_profile(self, identity):
        self.need_profile = identity is None or not identity.has_profile
        if self.need_profile:
            self.fields['name'] = forms.CharField(
                label='Tu nombre', max_length=60, help_text='Así te verán los demás. Después no podrás cambiarlo (solo el administrador).',
                initial=identity.name if identity else '')


class ProfileForm(forms.ModelForm):
    class Meta:
        model = Identity
        fields = ['name']
        labels = {'name': 'Tu nombre'}
        help_texts = {'name': 'Así te verán los demás. Después no podrás cambiarlo (solo el administrador).'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['name'].required = True


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('widget', MultipleFileInput(attrs={'accept': 'image/*'}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single = super().clean
        if isinstance(data, (list, tuple)):
            return [single(d, initial) for d in data if d]
        return [single(data, initial)] if data else []


class ItemForm(ProfileFieldsMixin, forms.ModelForm):
    images = MultipleImageField(required=False, label='Fotos',
                                help_text=f'Hasta {MAX_IMAGES} fotos (máx. {MAX_MB} MB cada una).')

    class Meta:
        model = Item
        fields = ['title', 'category', 'description', 'condition', 'area']
        widgets = {'description': forms.Textarea(attrs={'rows': 5})}

    def __init__(self, *args, existing=0, identity=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.existing = existing
        self.add_profile(identity)

    def clean_images(self):
        files = self.cleaned_data.get('images') or []
        if len(files) + self.existing > MAX_IMAGES:
            raise forms.ValidationError(f'Máximo {MAX_IMAGES} fotos por artículo.')
        for f in files:
            if f.size > MAX_MB * 1024 * 1024:
                raise forms.ValidationError(f'«{f.name}» pesa más de {MAX_MB} MB.')
        return files


class MessageForm(ProfileFieldsMixin, forms.ModelForm):
    class Meta:
        model = Message
        fields = ['body']
        labels = {'body': 'Mensaje privado'}
        widgets = {'body': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Escribe tu mensaje…'})}

    def __init__(self, *args, identity=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.add_profile(identity)
