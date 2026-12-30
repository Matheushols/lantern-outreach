from django.urls import path

from lantern.organization import views

urlpatterns = [
    path("health/", views.health, name="health"),
]
