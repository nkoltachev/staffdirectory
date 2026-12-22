from django.urls import path
from django.views.generic import RedirectView

from . import views

app_name = "directory"
urlpatterns = [
    path("", RedirectView.as_view(pattern_name="directory:employees"), name="home"),
    path("employees/", views.employees, name="employees"),
    path("departments/", views.departments, name="departments"),
    path("rooms/", views.rooms, name="rooms"),
    path("employees/<int:pk>/", views.employee_detail, name="employees_detail"),
    path("departments/<int:pk>/", views.department_detail, name="departments_detail"),
    path("rooms/<int:pk>/", views.room_detail, name="rooms_detail"),
]
