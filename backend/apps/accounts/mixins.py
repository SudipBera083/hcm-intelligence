from rest_framework.exceptions import PermissionDenied


class OrganizationScopedMixin:
    """Ensures all querysets and created objects are isolated to the user's organization."""

    def get_organization(self):
        user = self.request.user
        if not user or not user.is_authenticated or not user.organization_id:
            raise PermissionDenied("User must belong to an organization.")
        return user.organization

    def get_queryset(self):
        qs = super().get_queryset()
        return qs.filter(organization=self.get_organization())

    def perform_create(self, serializer):
        serializer.save(organization=self.get_organization())
