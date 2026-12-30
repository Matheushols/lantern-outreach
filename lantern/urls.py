from django.urls import path

from lantern.organization import views as organization

urlpatterns = [
    path("health/", organization.health, name="health"),
    path("sign-in/", organization.sign_in, name="sign-in"),
    path("sign-in/code/", organization.sign_in_code, name="sign-in-code"),
    path("sign-out/", organization.sign_out, name="sign-out"),
    path("", organization.home, name="home"),
]
