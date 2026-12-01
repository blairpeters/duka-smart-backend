from rest_framework.permissions import SAFE_METHODS, BasePermission


def get_role(user):


    profile = getattr(user, 'profile', None)
    return profile.role if profile else None


class IsShopMember(BasePermission):


    # Logged in AND belongs to a shop (owner or attendant)
    def has_permission(self, request, view):


        return bool(request.user and request.user.is_authenticated and get_role(request.user))


class IsOwner(IsShopMember):


    def has_permission(self, request, view):


        return super().has_permission(request, view) and get_role(request.user) == 'owner'


class IsOwnerOrReadOnly(IsShopMember):


    # Anyone in the shop can read (GET). Only the owner can change data.
    def has_permission(self, request, view):


        if not super().has_permission(request, view):
            return False
        return request.method in SAFE_METHODS or get_role(request.user) == 'owner'
