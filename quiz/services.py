from collections.abc import Mapping, Sequence

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Option, Question, Quiz

MAX_QUESTIONS_PER_QUIZ = 100
OPTIONS_PER_QUESTION = 4


def calculate_score(question_ids: Sequence[int], answers: Mapping[str, str]) -> int:
    """Score submitted answer IDs with one query for all correct options."""
    if not question_ids:
        return 0

    correct_answers = dict(
        Option.objects.filter(question_id__in=question_ids, is_correct=True)
        .values_list('question_id', 'pk')
    )
    return sum(
        question_id in correct_answers
        and answers.get(f'question_{question_id}') == str(correct_answers[question_id])
        for question_id in question_ids
    )


@transaction.atomic
def create_quiz_from_data(data: Mapping[str, object]) -> Quiz:
    """Validate and create a quiz and its questions/options as one unit."""
    title = str(data.get('title', '')).strip()
    category = str(data.get('category', '')).strip()
    if not title or not category or len(title) > 255 or len(category) > 255:
        raise ValidationError('Enter a title and category of no more than 255 characters.')

    getlist = getattr(data, 'getlist', None)
    if getlist is None:
        raise ValidationError('Question data is missing.')

    question_texts = [value.strip() for value in getlist('questions-text')]
    option_lists = [getlist(f'option-{number}') for number in range(1, OPTIONS_PER_QUESTION + 1)]
    correct_options = getlist('correct-option')
    count = len(question_texts)
    if not 1 <= count <= MAX_QUESTIONS_PER_QUIZ:
        raise ValidationError(f'Enter between 1 and {MAX_QUESTIONS_PER_QUIZ} questions.')
    if any(len(values) != count for values in option_lists) or len(correct_options) != count:
        raise ValidationError('Each question must include four options and one correct option.')

    normalized_options = [
        [str(option).strip() for option in values] for values in zip(*option_lists)
    ]
    if any(not question for question in question_texts):
        raise ValidationError('Question text cannot be blank.')
    if any(not option or len(option) > 255 for row in normalized_options for option in row):
        raise ValidationError('Options must contain 1 to 255 characters.')

    try:
        correct_indexes = [int(value) for value in correct_options]
    except (TypeError, ValueError) as error:
        raise ValidationError('Choose one correct option for every question.') from error
    if any(index < 1 or index > OPTIONS_PER_QUESTION for index in correct_indexes):
        raise ValidationError('Choose one correct option for every question.')

    quiz = Quiz.objects.create(title=title, category=category)
    for question_text, options, correct_index in zip(
        question_texts, normalized_options, correct_indexes
    ):
        question = Question.objects.create(quiz=quiz, text=question_text)
        Option.objects.bulk_create(
            [
                Option(question=question, text=text, is_correct=index == correct_index)
                for index, text in enumerate(options, start=1)
            ]
        )
    return quiz
