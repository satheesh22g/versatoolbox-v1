from django.urls import path

from . import cricket_views, panchangam_views, views

urlpatterns = [
    path("", views.index, name="index"),
    path('dashboard/', views.dashboard,name="dashboard"),
    path('qr/',views.qr),
    path('panchangam/', panchangam_views.panchangam, name='panchangam'),
    path('about/',views.about),
    path('cricket/', cricket_views.cricket, name='cricket'),
    path('cricket/india-live/', cricket_views.cricket_india, name='cricket_india'),
    path('cricket/<str:league_id>/<str:match_id>/commentary/', cricket_views.cricket_commentary, name='cricket_commentary'),
    path('cricket/<str:league_id>/<str:match_id>/', cricket_views.cricket_scorecard, name='cricket_scorecard'),
]
