"""Bounded, request-scoped Pillow processing for Image Studio."""

from io import BytesIO
from math import floor, sqrt

from django.conf import settings
from PIL import Image, ImageDraw, ImageFont, ImageOps, features

FORMATS = {'JPEG': ('jpg', 'image/jpeg'), 'PNG': ('png', 'image/png'),
           'WEBP': ('webp', 'image/webp'), 'BMP': ('bmp', 'image/bmp'), 'TIFF': ('tiff', 'image/tiff')}
RESAMPLE = Image.Resampling.LANCZOS


class ImageProblem(ValueError):
    pass


def supported_formats():
    return {name: entry for name, entry in FORMATS.items() if name != 'WEBP' or features.check('webp')}


def guard_size(size):
    width, height = size
    if min(size) < 1 or max(size) > 12000 or width * height > settings.MAX_IMAGE_PIXELS:
        raise ImageProblem('Image dimensions exceed the processing limit.')


def read_image(upload, *, metadata=False, keep_exif=False):
    try:
        with Image.open(upload) as source:
            if source.format not in supported_formats():
                raise ImageProblem('Choose JPEG, PNG, WebP, BMP or TIFF supported by this server.')
            guard_size(source.size)
            if getattr(source, 'n_frames', 1) > 1:
                raise ImageProblem('Animated and multi-page images are unsupported. Export a single frame first.')
            exif = source.getexif()
            details = {'format': source.format, 'bytes': upload.size}
            if metadata:
                details.update(
                    exif=bool(exif), gps=34853 in exif,
                    camera=' '.join(str(exif.get(key, ''))[:100] for key in (271, 272)).strip(),
                    timestamp=str(exif.get_ifd(34665).get(36867, exif.get(306, '')))[:60],
                    icc=bool(source.info.get('icc_profile')),
                )
            profile = source.info.get('icc_profile')
            ImageOps.exif_transpose(source, in_place=True)
            details.update(width=source.width, height=source.height)
            oriented_exif = source.getexif() if keep_exif else None
            image = source.convert('RGBA' if ('A' in source.getbands() or
                                              'transparency' in source.info) else 'RGB')
            image.info.clear()
            if oriented_exif:
                # Pixel rotation is already applied. Remove source geometry to avoid stale dimensions.
                for key in (256, 257, 274):
                    oriented_exif.pop(key, None)
                private = oriented_exif.get_ifd(34665)
                for key in (40962, 40963):
                    private.pop(key, None)
                image.info['preserved_exif'] = oriented_exif.tobytes()
            return image, details, profile
    except ImageProblem:
        raise
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise ImageProblem('This image is malformed or too large to decode safely.') from error


def crop(image, options):
    left, top, width, height = (options[key] / 100 for key in ('x', 'y', 'crop_width', 'crop_height'))
    if left + width > 1.000001 or top + height > 1.000001:
        raise ImageProblem('The crop must stay inside the original image.')
    box = (floor(left * image.width), floor(top * image.height),
           round((left + width) * image.width), round((top + height) * image.height))
    if box[2] <= box[0] or box[3] <= box[1]:
        raise ImageProblem('The crop is smaller than one pixel.')
    return image.crop(box)


def pixel_dimensions(options):
    width, height = options['width'], options['height']
    unit = options['unit']
    factor = {'px': 1, 'mm': options['dpi'] / 25.4, 'cm': options['dpi'] / 2.54}[unit]
    return round(float(width) * factor), round(float(height) * factor)


def resize(image, options, operation):
    if operation == 'resize' and options['resize_mode'] == 'percent':
        scale = options['percent'] / 100
        if options['no_upscale']:
            scale = min(1, scale)
        size = tuple(max(1, round(axis * scale)) for axis in image.size)
    else:
        size = pixel_dimensions(options)
        guard_size(size)
        if operation == 'passport':
            return ImageOps.fit(image, size, method=RESAMPLE)
        if options['resize_mode'] == 'fit' or options['lock_aspect']:
            scale = min(size[0] / image.width, size[1] / image.height)
            if options['no_upscale']:
                scale = min(1, scale)
            size = tuple(max(1, round(axis * scale)) for axis in image.size)
        elif options['no_upscale']:
            size = tuple(min(old, new) for old, new in zip(image.size, size))
    guard_size(size)
    return image.resize(size, RESAMPLE)


def background(image, color):
    flat = Image.new('RGB', image.size, color)
    flat.paste(image, mask=image.getchannel('A') if image.mode == 'RGBA' else None)
    return flat


def watermark(image, options, logo):
    if logo:
        with logo.convert('RGBA') as rgba:
            rgba.thumbnail((max(1, image.width // 3), max(1, image.height // 3)), RESAMPLE)
            stamp = rgba.copy()
    elif options['text']:
        font = ImageFont.load_default(size=options['font_size'])
        left, top, right, bottom = font.getbbox(options['text'])
        stamp = Image.new('RGBA', (max(1, right - left + 4), max(1, bottom - top + 4)))
        ImageDraw.Draw(stamp).text((2 - left, 2 - top), options['text'], font=font, fill=options['color'])
    else:
        raise ImageProblem('Enter watermark text or choose a logo.')
    with stamp:
        with stamp.rotate(options['angle'], resample=Image.Resampling.BICUBIC, expand=True) as rotated:
            rotated.thumbnail(image.size, RESAMPLE)
            rotated.putalpha(rotated.getchannel('A').point(lambda value: round(value * options['opacity'] / 100)))
            result = image.convert('RGBA')
            margin = options['margin']
            x = max(0, result.width - rotated.width - margin)
            y = max(0, result.height - rotated.height - margin)
            points = {'center': ((result.width - rotated.width) // 2, (result.height - rotated.height) // 2),
                      'top-left': (min(margin, x), min(margin, y)), 'top-right': (x, min(margin, y)),
                      'bottom-left': (min(margin, x), y), 'bottom-right': (x, y)}
            if options['position'] == 'repeat':
                step_x, step_y = rotated.width + max(24, margin), rotated.height + max(24, margin)
                # Prevent tiny stamps from creating an excessive number of composites.
                step_x = max(step_x, result.width // 20 or 1)
                step_y = max(step_y, result.height // 20 or 1)
                for top in range(0, y + 1, step_y):
                    for left in range(0, x + 1, step_x):
                        result.alpha_composite(rotated, (left, top))
            else:
                result.alpha_composite(rotated, points[options['position']])
            return result


def printable_sheet(image, options):
    dpi = options['dpi']
    size = round(210 / 25.4 * dpi), round(297 / 25.4 * dpi)
    guard_size(size)
    gap = round(5 / 25.4 * dpi)
    cols, rows = (size[0] - gap) // (image.width + gap), (size[1] - gap) // (image.height + gap)
    if cols * rows < 2:
        raise ImageProblem('Two copies do not fit on A4 at the requested print size.')
    result = Image.new('RGB', size, 'white')
    for row in range(rows):
        for col in range(cols):
            result.paste(image, (gap + col * (image.width + gap), gap + row * (image.height + gap)))
    return result


def transform(image, operation, options, logo):
    if operation in ('crop', 'passport', 'signature'):
        image = crop(image, options)
    if operation in ('resize', 'passport', 'signature'):
        image = resize(image, options, operation)
    if operation == 'rotate':
        rotations = {90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180,
                     270: Image.Transpose.ROTATE_90}
        for action in (rotations.get(options['rotation']),
                       Image.Transpose.FLIP_LEFT_RIGHT if options['flip_x'] else None,
                       Image.Transpose.FLIP_TOP_BOTTOM if options['flip_y'] else None):
            if action is not None:
                image = image.transpose(action)
    if operation == 'signature' and options['grayscale']:
        if image.mode == 'RGBA':
            image = background(image, options['background'])
        image = ImageOps.grayscale(image)
        if options['contrast']:
            image = ImageOps.autocontrast(image)
    if operation == 'passport':
        image = background(image, options['background'])
        if options['sheet']:
            image = printable_sheet(image, options)
    if operation == 'watermark':
        image = watermark(image, options, logo)
    return image


def encode(image, fmt, options, profile, operation):
    lossy = fmt in ('JPEG', 'WEBP')
    stored_exif = image.info.get('preserved_exif')
    target = int(options['target_kb'] * 1024)
    if fmt in ('JPEG', 'BMP') and image.mode == 'RGBA':
        image = background(image, options['background'])
    if fmt == 'BMP' and image.mode not in ('RGB', 'L'):
        image = image.convert('RGB')
    kwargs = {'dpi': (options['dpi'],) * 2} if operation == 'passport' and fmt in ('JPEG', 'PNG', 'TIFF') else {}
    if profile and options['keep_profile'] and operation == 'compress':
        kwargs['icc_profile'] = profile
    if operation == 'compress' and fmt in ('JPEG', 'PNG', 'WEBP') and stored_exif:
        kwargs['exif'] = stored_exif
    if fmt in ('JPEG', 'PNG'):
        kwargs['optimize'] = True
    if fmt == 'TIFF':
        kwargs['compression'] = 'tiff_adobe_deflate'

    best = None
    sizing_allowed = target and operation == 'compress' and options['allow_shrink']
    attempts = 4 if sizing_allowed else 1
    for attempt in range(attempts):
        quality = options['quality']
        qualities = [quality]
        if target and lossy:
            floor_quality = min(quality, options['min_quality'])
            qualities = sorted({quality, floor_quality, (quality + floor_quality) // 2,
                                (quality + 2 * floor_quality) // 3}, reverse=True)
        for value in qualities:
            with BytesIO() as output:
                image.save(output, format=fmt, **kwargs, **({'quality': value} if lossy else {}))
                data = output.getvalue()
            if best is None or len(data) < len(best[0]):
                best = (data, image.size)
            if not target or len(data) <= target:
                return data, image.size
        if attempt + 1 == attempts:
            break
        scale = min(.86, max(.45, sqrt(target / len(best[0])) * .94))
        size = tuple(max(min(axis, 64), floor(axis * scale)) for axis in image.size)
        if size == image.size:
            break
        image = image.resize(size, RESAMPLE)
    return best


def process(upload, operation, options, logo=None):
    original, details, profile = read_image(upload, metadata=operation == 'metadata',
                                             keep_exif=operation == 'compress' and options['keep_exif'])
    with original:
        transformed = transform(original, operation, options, logo)
        try:
            fmt = options['format'] or details['format']
            if options['sheet'] and fmt == 'WEBP':
                raise ImageProblem('Choose JPEG or PNG for a printable sheet with DPI information.')
            data, size = encode(transformed, fmt, options, profile, operation)
        finally:
            if transformed is not original:
                transformed.close()
    if len(data) > settings.MAX_CONVERSION_OUTPUT_SIZE:
        raise ImageProblem('The output exceeds the download limit. Choose smaller dimensions.')
    target = int(options['target_kb'] * 1024)
    return data, {'original': details, 'width': size[0], 'height': size[1], 'format': fmt,
                  'bytes': len(data), 'target_met': len(data) <= target if target else None}
