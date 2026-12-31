import logging
from difflib import SequenceMatcher
from pathlib import Path

from django import forms
from django.conf import settings
from django.shortcuts import render

from .utils import calculate_marks, check_plagiarism

logger = logging.getLogger(__name__)


def plagiarism_check(request):
    if request.method != 'POST':
        return render(request, 'plagiarism.html')

    uploaded_file = request.FILES.get('new_file')
    if uploaded_file is None:
        return render(request, 'plagiarism.html', {'message': 'Choose a text file to check.'})
    if Path(uploaded_file.name).suffix.lower() != '.txt':
        return render(request, 'plagiarism.html', {'message': 'Upload a UTF-8 text file.'})
    if uploaded_file.size > settings.MAX_UPLOAD_SIZE:
        return render(request, 'plagiarism.html', {'message': 'The file exceeds the upload limit.'})

    try:
        raw_text = uploaded_file.read(settings.MAX_UPLOAD_SIZE + 1)
        if len(raw_text) > settings.MAX_UPLOAD_SIZE:
            raise ValueError('The file exceeds the upload limit.')
        text = raw_text.decode('utf-8-sig')
        similarity = check_plagiarism(text)
        marks = calculate_marks(similarity * 100)
    except (UnicodeDecodeError, ValueError):
        return render(
            request,
            'plagiarism.html',
            {'message': 'The file must be a readable UTF-8 text document with content.'},
        )
    except Exception as error:
        logger.warning('Plagiarism check failed (%s).', type(error).__name__)
        return render(
            request,
            'plagiarism.html',
            {'message': 'The document could not be checked right now.'},
            status=503,
        )

    return render(
        request,
        'results.html',
        {
            'similarity_score': round(similarity * 100, 2),
            'message': None,
            'score': marks,
        },
    )


def marks_calculation(request):
    return render(request, 'marks_calculation.html')


class TextComparisonForm(forms.Form):
    text = forms.CharField(label='First passage', max_length=12000, widget=forms.Textarea(attrs={'rows': 7}))
    comparison = forms.CharField(label='Second passage', max_length=12000, widget=forms.Textarea(attrs={'rows': 7}))


def compare_text(request):
    form = TextComparisonForm(request.POST if request.method == 'POST' else None)
    similarity = None
    if form.is_valid():
        first = form.cleaned_data['text']
        second = form.cleaned_data['comparison']
        similarity = round(100 * SequenceMatcher(None, first, second).ratio(), 2)
    response = render(request, 'compare-text.html', {'form': form, 'similarity': similarity})
    response['Cache-Control'] = 'private, no-store'
    return response
