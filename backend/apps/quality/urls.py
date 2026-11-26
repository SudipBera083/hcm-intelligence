from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AIInvestigationViewSet,
    DashboardSummaryView,
    EmployeeMatchViewSet,
    ReconciliationJobViewSet,
    ReconciliationResultViewSet,
    ReportExportView,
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

urlpatterns = [
    path("dashboard/summary/", DashboardSummaryView.as_view(), name="dashboard-summary"),
    path(
        "reports/export/<str:report_type>/",
        ReportExportView.as_view(),
        name="report-export",
    ),
    path("", include(router.urls)),
]
