from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path, include

from accounts.views import EntrarView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("login/", EntrarView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("conta/", include("accounts.urls")),
    path("", include("dashboard.urls")),
    path("alunos/", include("alunos.urls")),
    path("contratos/", include("contratos.urls")),
    path("agenda/", include("agenda.urls")),
    path("financeiro/", include("financeiro.urls")),
    path("relatorios/", include("relatorios.urls")),
]
