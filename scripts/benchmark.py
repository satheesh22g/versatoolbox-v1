"""Run from the repository root with poetry run python -m scripts.benchmark."""
import os
import statistics
import time
import tracemalloc
from io import BytesIO

os.environ["DJANGO_SETTINGS_MODULE"] = "utility.test_settings"

import django
from django.conf import settings

settings.DATABASES["default"]["NAME"] = ":memory:"
start = time.perf_counter()
django.setup()
print(f"Django setup: {(time.perf_counter() - start) * 1000:.2f} ms")

import fitz
from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.test import Client


call_command("migrate", verbosity=0, interactive=False)
client = Client(HTTP_HOST="localhost")
user = get_user_model().objects.create_user("benchmark", email="bench@example.com")
client.force_login(user)
from calories_tracker.models import Consume, Food
from expense_tracker.models import Expense
from quiz.models import Option, Question, Quiz
from quiz.services import calculate_score

for food in Food.objects.all():
    Consume.objects.create(user=user, food_consumed=food, quantity=2)
Expense.objects.bulk_create([
    Expense(user=user, amount=20, date="2025-01-01", category="Sample", description="Sample")
    for _ in range(50)
])
quiz = Quiz.objects.create(title="Sample", category="Sample")
answers = {}
ids = []
for _ in range(20):
    question = Question.objects.create(quiz=quiz, text="Sample question")
    option = Option.objects.create(question=question, text="Answer", is_correct=True)
    ids.append(question.pk)
    answers[f"question_{question.pk}"] = str(option.pk)

with fitz.open() as document:
    document.new_page().insert_text((72, 72), "Benchmark PDF")
    pdf = document.tobytes()
with BytesIO() as buffer, Image.new("RGB", (640, 480), "white") as image:
    image.save(buffer, format="JPEG")
    jpeg = buffer.getvalue()


def check(response):
    try:
        if response.status_code != 200:
            raise RuntimeError(f"Unexpected HTTP status {response.status_code}")
        if response.streaming:
            for _ in response.streaming_content:
                pass
    finally:
        response.close()


def upload(path, field, filename, data):
    check(client.post(path, {field: SimpleUploadedFile(filename, data)}))


def score():
    if calculate_score(ids, answers) != len(ids):
        raise RuntimeError("Incorrect score")


workloads = {
    "home": lambda: check(client.get("/")),
    "QR": lambda: check(client.post("/qr/", {"url": "https://example.com"})),
    "expenses": lambda: check(client.get("/expenses/")),
    "calories": lambda: check(client.get("/calories/")),
    "quiz scoring": score,
    "PDF extraction": lambda: upload("/pdf-extraction/", "document", "sample.pdf", pdf),
    "JPEG to PDF": lambda: upload("/jpgtopdf/", "files", "sample.jpg", jpeg),
    "PDF to JPEG": lambda: upload("/pdftojpg/", "files", "sample.pdf", pdf),
    "plagiarism": lambda: upload("/plagiarism/", "new_file", "sample.txt", b"Sample benchmark text."),
}
for name, operation in workloads.items():
    for _ in range(3):
        operation()
    queries = []

    def count_query(execute, sql, params, many, context):
        queries.append(1)
        return execute(sql, params, many, context)

    with connection.execute_wrapper(count_query):
        operation()
    durations = []
    errors = 0
    cpu_start = time.process_time()
    for _ in range(30):
        start = time.perf_counter()
        try:
            operation()
        except RuntimeError:
            errors += 1
        durations.append((time.perf_counter() - start) * 1000)
    cpu_ms = (time.process_time() - cpu_start) * 1000
    tracemalloc.start()
    operation()
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    durations.sort()
    print(f"{name}: p50={statistics.median(durations):.2f} p95={durations[28]:.2f} "
          f"p99={durations[29]:.2f} ms, queries={len(queries)}, CPU={cpu_ms:.1f} ms/30, "
          f"Python peak={peak / 1024:.0f} KiB, errors={errors}/30")
    if errors:
        raise RuntimeError(f"{name} failed during measurement")

