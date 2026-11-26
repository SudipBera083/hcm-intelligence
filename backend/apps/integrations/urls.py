from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import AuditLogViewSet, DataSourceViewSet, IntegrationExecutionViewSet

router = DefaultRouter()
router.register("data-sources", DataSourceViewSet, basename="datasource")
router.register("executions", IntegrationExecutionViewSet, basename="execution")
router.register("audit-logs", AuditLogViewSet, basename="auditlog")

urlpatterns = [
    path("", include(router.urls)),
]
