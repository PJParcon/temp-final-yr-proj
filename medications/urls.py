from django.urls import path

from . import views

app_name = 'medications'

urlpatterns = [
    path('schedule/', views.medication_schedule, name='schedule'),
    path('', views.medication_list, name='list'),
    path('add/', views.medication_add, name='add'),
    path('<int:pk>/edit/', views.medication_edit, name='edit'),
    path('<int:pk>/delete/', views.medication_delete, name='delete'),
]
