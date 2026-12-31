from pathlib import Path

from django.conf import settings


MAIN_FILE_PATH = Path(settings.BASE_DIR) / 'plagiarism' / 'data' / 'main.txt'


def check_plagiarism(new_text: str) -> float:
    """Compare submitted text with the read-only reference corpus."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity

    reference_text = MAIN_FILE_PATH.read_text(encoding='utf-8')
    if not reference_text.strip() or not new_text.strip():
        raise ValueError('Both documents must contain text.')

    tfidf_matrix = TfidfVectorizer().fit_transform([reference_text, new_text])
    return float(cosine_similarity(tfidf_matrix[0], tfidf_matrix[1])[0][0])


def calculate_marks(similarity_percentage: float) -> int:
    if not 0 <= similarity_percentage <= 100:
        raise ValueError('Similarity percentage must be between 0 and 100.')
    if similarity_percentage >= 90:
        marks = 10 - ((similarity_percentage - 90) / 2)
    elif similarity_percentage >= 70:
        marks = 40 - ((similarity_percentage - 70) / 20) * 30
    else:
        marks = 100 - (similarity_percentage / 70) * 30
    return round(marks)
