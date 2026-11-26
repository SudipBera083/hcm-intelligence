from rest_framework.permissions import BasePermission, SAFE_METHODS

from .models import User


class IsOrganizationAdminOrReadOnly(BasePermission):
    """Allow read-only access to authenticated org users; mutations require ADMIN role."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.role == User.Role.ADMIN or request.user.is_superuser


class IsAnalystOrAdminOrReadOnly(BasePermission):
    """Allow read-only access to VIEWER; mutations require ANALYST or ADMIN role."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return (
            request.user.role in (User.Role.ADMIN, User.Role.ANALYST)
            or request.user.is_superuser
        )
