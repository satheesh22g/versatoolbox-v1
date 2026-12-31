"""Image Studio pages and CSRF-protected downloads."""

import json
from tempfile import SpooledTemporaryFile
from time import monotonic
from zipfile import ZipFile

from django import forms
from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from utility.temp_files import work_directory

from .image_catalog import TOOLS, TOOL_MAP
from .image_processing import ImageProblem, process, read_image, supported_formats

BATCH_ACTIONS = ('compress', 'resize', 'convert', 'metadata', 'watermark')
EXTENSIONS = supported_formats()


class ImageOptions(forms.Form):
    format = forms.ChoiceField(required=False)
    quality = forms.IntegerField(min_value=5, max_value=95, initial=82, required=False)
    min_quality = forms.IntegerField(min_value=5, max_value=95, initial=35, required=False)
    target_kb = forms.DecimalField(min_value=0, max_value=51200, initial=0, required=False)
    target_unit = forms.ChoiceField(choices=(('KB', 'KB'), ('MB', 'MB')), initial='KB', required=False)
    allow_shrink = forms.BooleanField(initial=True, required=False)
    keep_profile = forms.BooleanField(required=False)
    keep_exif = forms.BooleanField(required=False)
    width = forms.DecimalField(min_value=1, max_value=12000, initial=600, required=False)
    height = forms.DecimalField(min_value=1, max_value=12000, initial=600, required=False)
    unit = forms.ChoiceField(choices=[(x, x) for x in ('px', 'mm', 'cm')], initial='px', required=False)
    dpi = forms.IntegerField(min_value=72, max_value=600, initial=300, required=False)
    resize_mode = forms.ChoiceField(choices=(('fit', 'Fit within'), ('exact', 'Exact dimensions'),
                                            ('percent', 'Percentage')), initial='fit', required=False)
    percent = forms.IntegerField(min_value=1, max_value=400, initial=50, required=False)
    lock_aspect = forms.BooleanField(initial=True, required=False)
    no_upscale = forms.BooleanField(required=False)
    x = forms.FloatField(min_value=0, max_value=99.99, initial=0, required=False)
    y = forms.FloatField(min_value=0, max_value=99.99, initial=0, required=False)
    crop_width = forms.FloatField(min_value=.01, max_value=100, initial=100, required=False)
    crop_height = forms.FloatField(min_value=.01, max_value=100, initial=100, required=False)
    rotation = forms.TypedChoiceField(coerce=int, choices=[(x, x) for x in (0, 90, 180, 270)],
                                       initial=0, required=False)
    flip_x = forms.BooleanField(required=False)
    flip_y = forms.BooleanField(required=False)
    grayscale = forms.BooleanField(initial=True, required=False)
    contrast = forms.BooleanField(required=False)
    sheet = forms.BooleanField(required=False)
    text = forms.CharField(max_length=120, required=False)
    font_size = forms.IntegerField(min_value=8, max_value=240, initial=36, required=False)
    opacity = forms.IntegerField(min_value=1, max_value=100, initial=45, required=False)
    angle = forms.IntegerField(min_value=-180, max_value=180, initial=0, required=False)
    margin = forms.IntegerField(min_value=0, max_value=500, initial=16, required=False)
    position = forms.ChoiceField(choices=[(x, x.replace('-', ' ').title()) for x in
                                          ('bottom-right', 'bottom-left', 'top-left', 'top-right', 'center', 'repeat')],
                                 initial='bottom-right', required=False)
    color = forms.RegexField(r'\A#[0-9a-fA-F]{6}\Z', initial='#ffffff', required=False)
    background = forms.RegexField(r'\A#[0-9a-fA-F]{6}\Z', initial='#ffffff', required=False)
    prefix = forms.RegexField(r'\A[A-Za-z0-9_-]{1,40}\Z', initial='versa-image', required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['format'].choices = [('', 'Match original'), *((fmt, fmt.title()) for fmt in EXTENSIONS)]

    def clean(self):
        data = super().clean()
        for name, field in self.fields.items():
            if name in data and data[name] in (None, '') and field.initial is not None:
                data[name] = field.initial
        if data.get('target_unit') == 'MB' and data.get('target_kb') is not None:
            data['target_kb'] *= 1024
            if data['target_kb'] > 51200:
                self.add_error('target_kb', 'The size limit cannot exceed 50 MB.')
        return data


def _image_response(data, info, name):
    ext, content_type = EXTENSIONS[info['format']]
    response = HttpResponse(data, content_type=content_type)
    response['Content-Disposition'] = f'attachment; filename="{name}.{ext}"'
    response['X-Image-Studio'] = json.dumps(info, separators=(',', ':'))
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


def _batch(uploads, action, options, logo):
    spool = SpooledTemporaryFile(max_size=1024 * 1024, dir=work_directory())
    entries = []
    deadline = monotonic() + settings.IMAGE_STUDIO_BATCH_SECONDS
    try:
        with ZipFile(spool, 'w') as archive:
            for index, upload in enumerate(uploads, 1):
                try:
                    if monotonic() >= deadline:
                        raise ImageProblem('The batch time budget was reached.')
                    data, info = process(upload, action, options, logo)
                    if spool.tell() + len(data) > settings.MAX_CONVERSION_OUTPUT_SIZE:
                        raise ImageProblem('The ZIP size limit was reached.')
                    name = f"{options['prefix']}-{index}.{EXTENSIONS[info['format']][0]}"
                    archive.writestr(name, data)
                    entries.append({'name': name, 'format': info['format'], 'bytes': len(data), 'width': info['width'],
                                    'height': info['height'], 'target_met': info['target_met']})
                except (ImageProblem, OSError) as error:
                    entries.append({'error': str(error) if isinstance(error, ImageProblem) else
                                    'This file could not be encoded.'})
            archive.writestr('results.json', json.dumps(entries, indent=2))
        spool.seek(0)
        response = FileResponse(spool, as_attachment=True, filename=f"{options['prefix']}.zip",
                                content_type='application/zip')
        response['X-Image-Studio'] = json.dumps(entries, separators=(',', ':'))
        response['Cache-Control'] = 'private, no-store'
        return response
    except Exception:
        spool.close()
        raise


@require_http_methods(['GET', 'POST'])
def image_studio(request, operation=None):
    if operation and operation not in TOOL_MAP:
        raise Http404
    if not operation:
        if request.method != 'GET':
            return JsonResponse({'error': 'Choose an operation first.'}, status=400)
        return render(request, 'image-studio.html', {'groups': (
            ('Quick tools', TOOLS[:6]), ('Specialized tools', TOOLS[6:]),
        )})

    if request.method == 'GET':
        return render(request, 'image-editor.html', {
            'operation': operation, 'tool': TOOL_MAP[operation], 'formats': EXTENSIONS,
            'upload_limit': settings.MAX_UPLOAD_SIZE, 'pixel_limit': settings.MAX_IMAGE_PIXELS,
            'max_files': settings.IMAGE_STUDIO_MAX_FILES, 'batch_actions': [(key, TOOL_MAP[key][0]) for key in BATCH_ACTIONS],
        })

    declared_size = request.META.get('CONTENT_LENGTH') or '0'
    if not declared_size.isdecimal() or len(declared_size) > 12:
        return JsonResponse({'error': 'The upload size is invalid.'}, status=400)
    if int(declared_size) > settings.MAX_UPLOAD_SIZE + 65536:
        return JsonResponse({'error': 'The files exceed the total upload limit.'}, status=413)
    uploads = request.FILES.getlist('files')
    mark = request.FILES.getlist('logo')
    options_form = ImageOptions(request.POST)
    batch = operation == 'batch'
    action = request.POST.get('action', 'compress') if batch else operation
    try:
        if batch and action not in BATCH_ACTIONS:
            raise ImageProblem('Choose a supported batch operation.')
        if not 1 <= len(uploads) <= (settings.IMAGE_STUDIO_MAX_FILES if batch else 1):
            raise ImageProblem(f'Choose up to {settings.IMAGE_STUDIO_MAX_FILES} images.' if batch else 'Choose one image.')
        if len(mark) > 1 or (mark and action != 'watermark'):
            raise ImageProblem('Choose at most one logo for watermarking.')
        if sum(item.size for item in uploads + mark) > settings.MAX_UPLOAD_SIZE:
            raise ImageProblem('The files exceed the total upload limit.')
        if not options_form.is_valid():
            name, errors = next(iter(options_form.errors.items()))
            raise ImageProblem(f"{name.replace('_', ' ').capitalize()}: {errors[0]}")
        options = options_form.cleaned_data
        if action == 'signature' and options['format'] not in ('JPEG', 'PNG'):
            raise ImageProblem('Choose JPEG or PNG for the signature.')
        if action == 'compress' and options['format'] not in ('', 'JPEG', 'PNG', 'WEBP'):
            raise ImageProblem('Choose JPEG, PNG or WebP for compression.')
        if action == 'metadata':
            options['format'] = ''
            if not batch and request.POST.get('inspect') == '1':
                original, details, _ = read_image(uploads[0], metadata=True)
                original.close()
                response = JsonResponse(details)
                response['Cache-Control'] = 'private, no-store'
                return response
        logo = None
        if mark:
            logo, _, _ = read_image(mark[0])
            logo.thumbnail((1024, 1024))
        try:
            if batch and request.POST.get('individual') != '1':
                return _batch(uploads, action, options, logo)
            if len(uploads) != 1:
                raise ImageProblem('Choose one file to download individually.')
            data, info = process(uploads[0], action, options, logo)
            return _image_response(data, info, options['prefix'])
        finally:
            if logo:
                logo.close()
    except (ImageProblem, OSError) as error:
        message = str(error) if isinstance(error, ImageProblem) else 'The image could not be encoded with these settings.'
        response = JsonResponse({'error': message}, status=400)
        response['Cache-Control'] = 'private, no-store'
        return response
