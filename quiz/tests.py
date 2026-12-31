import pytest
from django.core.exceptions import ValidationError
from django.http import QueryDict
from django.urls import reverse
from django.utils import timezone

from quiz.models import Option, Question, Quiz, QuizTaker
from quiz.services import calculate_score, create_quiz_from_data
from users.models import CustomUser


@pytest.mark.django_db
def test_score_uses_one_correct_option_query(django_assert_num_queries):
    quiz = Quiz.objects.create(title='Basics', category='General')
    first = Question.objects.create(quiz=quiz, text='First?')
    second = Question.objects.create(quiz=quiz, text='Second?')
    first_answer = Option.objects.create(question=first, text='A', is_correct=True)
    Option.objects.create(question=second, text='B', is_correct=True)
    answers = {f'question_{first.pk}': str(first_answer.pk), f'question_{second.pk}': 'wrong'}

    with django_assert_num_queries(1):
        score = calculate_score([first.pk, second.pk], answers)

    assert score == 1


@pytest.mark.django_db
def test_quiz_cooldown_survives_a_new_session(client):
    user = CustomUser.objects.create_user(username='quiz-taker', password='safe-test-password')
    quiz = Quiz.objects.create(title='Basics', category='General')
    Question.objects.create(quiz=quiz, text='First?')
    QuizTaker.objects.create(user=user, quiz=quiz, score=0, created_at=timezone.now())
    client.force_login(user)

    response = client.get(reverse('take_quiz', args=(quiz.pk,)))

    assert response.status_code == 200
    assert response.templates[0].name == 'too_soon.html'


@pytest.mark.django_db
def test_quiz_create_rejects_incomplete_options_without_partial_records():
    data = QueryDict('', mutable=True)
    data.update({'title': 'Basics', 'category': 'General'})
    data.setlist('questions-text', ['First?'])
    data.setlist('option-1', ['A'])
    data.setlist('option-2', ['B'])
    data.setlist('option-3', ['C'])
    data.setlist('option-4', ['D'])
    data.setlist('correct-option', [])

    with pytest.raises(ValidationError):
        create_quiz_from_data(data)

    assert Quiz.objects.count() == 0

@pytest.mark.django_db
def test_legacy_attempt_without_timestamp_does_not_trigger_cooldown(client):
    user = CustomUser.objects.create_user(
        username='legacy-quiz-user', email='legacy@example.com'
    )
    quiz = Quiz.objects.create(title='Legacy', category='General')
    Question.objects.create(quiz=quiz, text='Sample question')
    QuizTaker.objects.create(user=user, quiz=quiz, score=0, created_at=None)
    client.force_login(user)

    response = client.get(reverse('take_quiz', args=(quiz.pk,)))

    assert response.status_code == 200
    assert response.templates[0].name == 'take_quiz.html'
