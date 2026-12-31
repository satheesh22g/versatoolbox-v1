from django.urls import path
from . import views

urlpatterns = [
    path('convertor/compare-text/', views.compare_text, name='compare_text'),
    path('plagiarism/', views.plagiarism_check, name='plagiarism_check'),
    path('marks_calculation/', views.marks_calculation, name='marks_calculation'),
]

