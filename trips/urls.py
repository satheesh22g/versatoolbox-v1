from django.urls import path

from . import views

app_name = 'trips'
urlpatterns = [
    path('',views.index,name='index'),
    path('new/',views.edit,name='new'),
    path('notification/<int:pk>/',views.notification,name='notification'),
    path('<int:pk>/edit/',views.edit,name='edit'),
    path('<int:pk>/action/',views.action,name='action'),
    path('<int:pk>/print/',views.printable,name='print'),
    path('<int:pk>/calendar.ics',views.export,name='export'),
    path('<int:pk>/calendar/<slug:kind>/<int:record_id>.ics',views.export,name='event'),
    path('<int:pk>/add/<slug:kind>/',views.record,name='add'),
    path('<int:pk>/record/<slug:kind>/<int:record_id>/',views.record,name='record'),
    path('<int:pk>/<slug:section>/',views.workspace,name='workspace'),
]
