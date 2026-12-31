"""Build validated QR payloads and render an actual QR matrix."""
from base64 import b64encode
from io import BytesIO
from urllib.parse import quote

from django import forms
from django.core.validators import RegexValidator, URLValidator


def escape_wifi(text):
    return ''.join('\\' + char if char in '\\;,:"' else char for char in text)


def escape_card(text):
    return text.replace('\\', '\\\\').replace('\r', '').replace('\n', '\\n').replace(';', r'\;').replace(',', r'\,')


def luminance(color):
    channels = [int(color[index:index+2], 16) / 255 for index in (1, 3, 5)]
    linear = [value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4 for value in channels]
    return sum(value * weight for value, weight in zip(linear, (.2126, .7152, .0722)))


class StudioForm(forms.Form):
    kind = forms.ChoiceField(choices=[
        ('text', 'Plain text'), ('url', 'Web address'), ('wifi', 'Wi-Fi'),
        ('contact', 'Contact card'), ('email', 'Email'), ('phone', 'Telephone'),
    ])
    url = forms.CharField(label='Content', max_length=1200, required=False, widget=forms.Textarea(attrs={'rows': 3}))
    secondary = forms.CharField(label='Wi-Fi password or contact phone (optional)', max_length=128, required=False, strip=False)
    email = forms.EmailField(label='Contact email (optional)', required=False)
    security = forms.ChoiceField(label='Wi-Fi security', choices=[('WPA', 'WPA/WPA2'), ('WEP', 'WEP'), ('nopass', 'Open')], required=False)
    foreground = forms.CharField(initial='#000000', validators=[RegexValidator(r'^#[0-9a-fA-F]{6}$')], widget=forms.TextInput(attrs={'type': 'color'}))
    background = forms.CharField(initial='#ffffff', validators=[RegexValidator(r'^#[0-9a-fA-F]{6}$')], widget=forms.TextInput(attrs={'type': 'color'}))
    size = forms.IntegerField(label='Image size (pixels)', min_value=192, max_value=1024, initial=320)
    correction = forms.ChoiceField(label='Error correction', choices=[('L', 'Low'), ('M', 'Medium'), ('Q', 'Quartile'), ('H', 'High')], initial='M')

    def clean(self):
        data = super().clean()
        value = data.get('url', '')
        kind = data.get('kind')
        if not value:
            self.add_error('url', 'Enter content to encode.')
            return data
        secondary = data.get('secondary', '')
        email = data.get('email', '')
        if kind == 'url':
            URLValidator(schemes=['http', 'https'])(value)
        elif kind == 'wifi':
            security = data.get('security') or 'WPA'
            if security != 'nopass' and not secondary:
                self.add_error('secondary', 'Enter the network password or choose Open.')
            value = f'WIFI:T:{security};S:{escape_wifi(value)};'
            if security != 'nopass':
                value += f'P:{escape_wifi(secondary)};'
            value += ';'
        elif kind == 'contact':
            value = '\r\n'.join([
                'BEGIN:VCARD', 'VERSION:3.0', f'N:{escape_card(value)};;;;',
                f'FN:{escape_card(value)}', f'TEL:{escape_card(secondary)}',
                f'EMAIL:{escape_card(email)}', 'END:VCARD',
            ])
        elif kind == 'email':
            value = 'mailto:' + quote(forms.EmailField().clean(value), safe='@')
        elif kind == 'phone':
            import phonenumbers
            try:
                number = phonenumbers.parse(value)
                if not phonenumbers.is_possible_number(number):
                    raise ValueError
            except (phonenumbers.NumberParseException, ValueError) as error:
                raise forms.ValidationError('Use an international phone number beginning with +.') from error
            value = 'tel:' + phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)
        fg, bg = data.get('foreground'), data.get('background')
        if fg and bg and (luminance(bg) + .05) / (luminance(fg) + .05) < 4.5:
            self.add_error('foreground', 'Use a darker foreground and a light, contrasting background.')
        data['payload'] = value
        return data


def render_code(data):
    import qrcode
    from PIL import Image, ImageDraw

    correction = getattr(qrcode.constants, 'ERROR_CORRECT_' + data['correction'])
    qr = qrcode.QRCode(error_correction=correction, border=4)
    qr.add_data(data['payload'])
    matrix = qr.get_matrix()
    size = data['size']
    n = len(matrix)
    scale = size // n
    if scale < 2:
        raise ValueError('Choose a larger size or shorten the content to keep each module readable.')
    fg, bg = data['foreground'], data['background']
    origin = (size - n * scale) // 2
    path = []
    with Image.new('RGB', (size, size), bg) as bitmap, BytesIO() as output:
        draw = ImageDraw.Draw(bitmap)
        for y, row in enumerate(matrix):
            for x, dark in enumerate(row):
                if dark:
                    left, top = origin + x * scale, origin + y * scale
                    draw.rectangle((left, top, left + scale - 1, top + scale - 1), fill=fg)
                    path.append(f'M{x} {y}h1v1h-1z')
        bitmap.save(output, format='PNG')
        png = b64encode(output.getvalue()).decode()
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 {n} {n}" '
           f'shape-rendering="crispEdges"><rect width="{n}" height="{n}" fill="{bg}"/>'
           f'<path fill="{fg}" d="{"".join(path)}"/></svg>')
    return {'png': f'data:image/png;base64,{png}', 'svg': f'data:image/svg+xml;base64,{b64encode(svg.encode()).decode()}'}
