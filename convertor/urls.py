from django.urls import path
from . import views
from .image_studio import image_studio

urlpatterns = [
    path('images/', image_studio, name='image_studio'),
    path('images/<slug:operation>/', image_studio, name='image_operation'),
    path('convertor/pdf/', views.pdf_studio, name='pdf_studio'),
    path('convertor/', views.convert_home),
    path('jpgtopdf/', views.jpg_to_pdf),
    path('pdftojpg/', views.pdf_to_jpg),
    path('doctopdf/', views.docx_to_pdf),
]
