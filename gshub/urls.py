from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include
from django.contrib.auth import views as auth_views
from core import views as core_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("login/", core_views.RoleLoginView.as_view(), name="login"),
    path("about/", core_views.about, name="about"),
    path("register/", core_views.register, name="register"),
    path("post-login/", core_views.post_login, name="post_login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("", include("core.urls")),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
