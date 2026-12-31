from django.urls import path

from . import views

urlpatterns = [
    path('extract/', views.pdf_extraction, name='home'),
    path('pdf-extraction/', views.pdf_extraction, name='pdf_extraction'),
    path('pdf-extraction/result/<uuid:identifier>/', views.extraction_download, name='extraction_download'),
    path('media/documents/<path:path>', views.private_document),
]
