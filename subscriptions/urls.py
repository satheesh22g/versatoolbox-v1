from django.urls import path

from . import views

app_name = 'subscriptions'
urlpatterns = [
    path('', views.workspace, name='home'),
    path('new/', views.edit, name='new'),
    path('timezone/', views.browser_timezone, name='timezone'),
    path('payment/<int:pk>/reverse/', views.reverse_payment, name='reverse'),
    path('notification/<int:pk>/', views.notification, name='notification'),
    path('item/<int:pk>/', views.detail, name='detail'),
    path('item/<int:pk>/edit/', views.edit, name='edit'),
    path('item/<int:pk>/status/', views.state, name='state'),
    path('item/<int:pk>/pay/', views.pay, name='pay'),
    path('item/<int:pk>/reminder/', views.reminder, name='reminder'),
    path('<slug:section>/', views.workspace, name='workspace'),
]
