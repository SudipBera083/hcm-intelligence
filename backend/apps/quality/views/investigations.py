from rest_framework import status, viewsets
from rest_framework.response import Response

from apps.accounts.mixins import OrganizationScopedMixin
from apps.accounts.permissions import IsAnalystOrAdminOrReadOnly

from ..ai_service import GeminiInvestigationService, gather_investigation_evidence
from ..models import AIInvestigation
from ..serializers import AIInvestigationSerializer


class AIInvestigationViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    queryset = AIInvestigation.objects.select_related("requested_by").all()
    serializer_class = AIInvestigationSerializer
    permission_classes = [IsAnalystOrAdminOrReadOnly]
    http_method_names = ["get", "post", "head", "options"]
    filterset_fields = ["target_type", "status"]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        org = self.get_organization()

        title = serializer.validated_data["title"]
        target_type = serializer.validated_data.get(
            "target_type", AIInvestigation.TargetType.GENERAL
        )
        target_id = serializer.validated_data.get("target_id", "")
        issue_type = serializer.validated_data.get("issue_type", AIInvestigation.IssueType.GENERAL)
        prompt_summary = serializer.validated_data.get("prompt_summary", "")

        evidence = gather_investigation_evidence(org, target_type, target_id)
        evidence["organization"] = org.name
        evidence["prompt_summary"] = prompt_summary

        analysis = GeminiInvestigationService.analyze_issue(title, evidence, issue_type=issue_type)
        investigation = AIInvestigation.objects.create(
            organization=org,
            title=title,
            target_type=target_type,
            target_id=target_id,
            issue_type=analysis["issue_type"],
            severity=analysis["severity"],
            confidence=analysis["confidence"],
            prompt_summary=prompt_summary,
            investigation_summary=analysis["investigation_summary"],
            status=analysis["status"],
            model_used=analysis["model_used"],
            confirmed_facts_json=analysis["confirmed_facts"],
            possible_causes_json=analysis["possible_causes"],
            evidence_references_json=analysis["evidence_references"],
            recommended_actions_json=analysis["recommended_actions"],
            technical_report_markdown=analysis["technical_report_markdown"],
            requested_by=request.user,
        )
        return Response(
            AIInvestigationSerializer(investigation).data,
            status=status.HTTP_201_CREATED,
        )
