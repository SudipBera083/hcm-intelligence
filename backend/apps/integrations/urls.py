from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AuditLogViewSet,
    BackgroundTaskRunViewSet,
    DataSourceViewSet,
    IntegrationExecutionViewSet,
    MonitoringSummaryView,
    SyncScheduleViewSet,
    WebhookDeliveryViewSet,
    WebhookEndpointViewSet,
)

router = DefaultRouter()
router.register("data-sources", DataSourceViewSet, basename="datasource")
router.register("executions", IntegrationExecutionViewSet, basename="execution")
router.register("audit-logs", AuditLogViewSet, basename="auditlog")
router.register("tasks", BackgroundTaskRunViewSet, basename="backgroundtask")
router.register("sync-schedules", SyncScheduleViewSet, basename="syncschedule")
router.register("webhooks", WebhookEndpointViewSet, basename="webhook")
router.register("webhook-deliveries", WebhookDeliveryViewSet, basename="webhookdelivery")

urlpatterns = [
    path("monitoring/summary/", MonitoringSummaryView.as_view(), name="monitoring-summary"),
    path("", include(router.urls)),
]
