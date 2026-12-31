from django.shortcuts import render



def index(request):
    return render(request, 'index.html')


def dashboard(request):
    return render(request, 'dashboard.html')


def qr(request):
    from qrcode.exceptions import DataOverflowError
    from .qr_studio import StudioForm, render_code

    data = None
    if request.method == 'POST':
        data = {'kind': 'text', 'foreground': '#000000', 'background': '#ffffff',
                'size': '320', 'correction': 'M', **request.POST.dict()}
    form = StudioForm(data)
    code = None
    if form.is_valid():
        try:
            code = render_code(form.cleaned_data)
        except (DataOverflowError, ValueError):
            form.add_error(None, 'Try shorter content, a larger image, or lower error correction.')
    response = render(request, 'qr.html', {'form': form, 'code': code})
    response['Cache-Control'] = 'private, no-store'
    return response


def about(request):
    return render(request, 'about.html')
