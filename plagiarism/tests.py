import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from plagiarism.utils import MAIN_FILE_PATH, calculate_marks, check_plagiarism


def test_similarity_check_does_not_change_reference_corpus():
    reference = MAIN_FILE_PATH.read_text(encoding='utf-8')

    assert check_plagiarism(reference) == pytest.approx(1.0)
    assert MAIN_FILE_PATH.read_text(encoding='utf-8') == reference


def test_marks_calculation_preserves_existing_ranges():
    assert calculate_marks(100) == 5
    assert calculate_marks(80) == 25
    assert calculate_marks(0) == 100


def test_plagiarism_view_rejects_non_text_upload(client):
    upload = SimpleUploadedFile('document.pdf', b'%PDF-not-a-text-file')

    response = client.post(reverse('plagiarism_check'), {'new_file': upload})

    assert response.status_code == 200
    assert b'Upload a UTF-8 text file.' in response.content
