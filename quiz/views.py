from datetime import timedelta

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Count, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from users.models import CustomUser

from .models import Question, Quiz, QuizTaker
from .services import calculate_score, create_quiz_from_data


@login_required
def quiz_list(request):
    quizzes = Quiz.objects.annotate(question_count=Count('question')).order_by('title')
    return render(request, 'quiz_list.html', {'quizzes': quizzes})


@login_required
@require_http_methods(['GET', 'POST'])
def take_quiz(request, quiz_id):
    quiz = get_object_or_404(Quiz, pk=quiz_id)
    questions = list(
        Question.objects.filter(quiz=quiz).prefetch_related('option_set').order_by('pk')
    )

    last_attempt = (
        QuizTaker.objects.filter(user=request.user, quiz=quiz, created_at__isnull=False)
        .order_by('-created_at', '-pk')
        .first()
    )
    if last_attempt:
        cooldown = timedelta(days=7 if last_attempt.score == len(questions) else 1)
        remaining = last_attempt.created_at + cooldown - timezone.now()
        if remaining.total_seconds() > 0:
            if last_attempt.score == len(questions):
                return render(
                    request,
                    'quiz_restriction.html',
                    {'quiz': quiz, 'cooldown_period': cooldown},
                )
            return render(
                request,
                'too_soon.html',
                {'quiz': quiz, 'time_remaining': remaining},
            )

    if request.method == 'POST':
        score = calculate_score([question.pk for question in questions], request.POST)
        QuizTaker.objects.create(user=request.user, quiz=quiz, score=score)
        return redirect('leaderboard')

    return render(request, 'take_quiz.html', {'quiz': quiz, 'questions': questions})


def leaderboard(request):
    results = (
        QuizTaker.objects.values('user__username')
        .annotate(total_score=Sum('score'))
        .order_by('-total_score', 'user__username')
    )
    return render(request, 'leaderboard.html', {'leaderboard': results})


def user_scores(request, username):
    user = get_object_or_404(CustomUser, username=username)
    scores = QuizTaker.objects.filter(user=user).select_related('quiz').order_by('-created_at')
    return render(request, 'user_scores.html', {'user_scores': scores})


@staff_member_required
def create_quiz(request):
    if request.method == 'POST':
        try:
            quiz = create_quiz_from_data(request.POST)
        except ValidationError as error:
            messages.error(request, error.messages[0])
        else:
            messages.success(request, 'Quiz created successfully.')
            return redirect('quiz_list')
    return render(request, 'create_quiz.html')


@staff_member_required
@require_POST
def delete_quiz(request, quiz_id):
    quiz = get_object_or_404(Quiz, pk=quiz_id)
    quiz.delete()
    messages.success(request, 'Quiz deleted successfully.')
    return redirect('quiz_list')

