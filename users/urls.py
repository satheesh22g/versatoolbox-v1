# users/urls.py

from django.urls import path
from . import views
from . import google_auth
from .views import ProfileView,admin_user_management,feedback,view_reports
urlpatterns = [
    path('register/', google_auth.google_register, name='google_register'),
    path('accounts/google/login/', google_auth.google_start, name='google_login'),
    path('accounts/google/login/callback/', google_auth.google_callback, name='google_callback'),
    path('profile/google/disconnect/', google_auth.google_disconnect, name='google_disconnect'),
    path('login/', views.user_login, name='login'),
    path('logout/',views.user_logout,name = 'logout'),
    path('profile/', ProfileView.as_view(), name='profile'),
    path('admin-user_management/', admin_user_management, name='admin_user_management'),
    path('password-change/', views.password_change, name='password_change'),


    path('feedback/', feedback, name='feedback'),
    path('error-report/', views.error_report, name='error_report'),
    path('view-reports/<int:report_id>/screenshot/', views.report_screenshot, name='report_screenshot'),
    path('view-reports', view_reports, name='view_reports'),


]

