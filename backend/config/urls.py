from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

from .health import liveness_check, readiness_check

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", liveness_check, name="health_check"),
    path("api/health/live/", liveness_check, name="health_live"),
    path("api/health/ready/", readiness_check, name="health_ready"),
    # API Documentation
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
    # API v1
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.integrations.urls")),
    path("api/v1/", include("apps.employees.urls")),
    path("api/v1/", include("apps.quality.urls")),
]
