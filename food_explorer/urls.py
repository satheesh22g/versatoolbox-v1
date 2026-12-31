from django.urls import path
from . import views
app_name='food'
urlpatterns=[
    path('',views.discovery,name='home'),
    path('location/',views.location_center,name='location'),
    path('locations/',views.locations,name='locations'),
    path('methodology/',views.methodology,name='methodology'),
    path('submit/',views.submit,name='submit'),
    path('places/select/',views.select_google,name='select_google'),
    path('<uuid:pk>/',views.detail,name='detail'),
    path('<uuid:pk>/rate/',views.rate,name='rate'),
    path('<uuid:pk>/save/',views.save,name='save'),
    path('<uuid:pk>/report/',views.report,name='report'),
    path('<uuid:pk>/add/<slug:kind>/',views.integration,name='integration'),
]
