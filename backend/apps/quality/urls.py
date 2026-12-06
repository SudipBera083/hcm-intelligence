from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AIInvestigationViewSet,
    DashboardSummaryView,
    DataDriftRecordViewSet,
    DemoWorkflowStatusView,
    EmployeeMatchViewSet,
    ExecutiveAnalyticsView,
    IntegrationSLAPolicyViewSet,
    ReconciliationJobViewSet,
    ReconciliationResultViewSet,
    ReportExportView,
    ReportPDFExportView,
    ValidationResultViewSet,
    ValidationRuleViewSet,
)

router = DefaultRouter()
router.register("validation-rules", ValidationRuleViewSet, basename="validationrule")
router.register("validation-results", ValidationResultViewSet, basename="validationresult")
router.register("reconciliation-jobs", ReconciliationJobViewSet, basename="reconciliationjob")
router.register(
    "reconciliation-results", ReconciliationResultViewSet, basename="reconciliationresult"
)
router.register("identity-matches", EmployeeMatchViewSet, basename="employeematch")
router.register("investigations", AIInvestigationViewSet, basename="aiinvestigation")
router.register("drift", DataDriftRecordViewSet, basename="datadrift")
router.register("sla-policies", IntegrationSLAPolicyViewSet, basename="slapolicy")

urlpatterns = [
    path("dashboard/summary/", DashboardSummaryView.as_view(), name="dashboard-summary"),
    path("demo/workflow/", DemoWorkflowStatusView.as_view(), name="demo-workflow"),
    path("analytics/executive/", ExecutiveAnalyticsView.as_view(), name="executive-analytics"),
    path(
        "reports/export/<str:report_type>/",
        ReportExportView.as_view(),
        name="report-export",
    ),
    path(
        "reports/pdf/<str:report_type>/",
        ReportPDFExportView.as_view(),
        name="report-pdf-export",
    ),
    path("", include(router.urls)),
]
