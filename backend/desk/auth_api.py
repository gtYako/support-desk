from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from rest_framework import generics, permissions, serializers, views
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework_simplejwt.views import TokenObtainPairView
from .roles import APPLICANT, role
from .labels import user_label

class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False, validators=[validate_password])
    class Meta:
        model = get_user_model()
        fields = ('id', 'username', 'password')
    def create(self, data):
        user = get_user_model().objects.create_user(**data)
        user.groups.add(Group.objects.get(name=APPLICANT))
        return user

class RegisterView(generics.CreateAPIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    serializer_class = RegisterSerializer

class LoginThrottle(AnonRateThrottle):
    scope = 'login'

class LoginView(TokenObtainPairView):
    throttle_classes = [LoginThrottle]

class MeView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]
    def get(self, request):
        return Response({'id':request.user.id, 'username':request.user.username, 'role':role(request.user)})

class WorkersView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]
    def get(self, request):
        from rest_framework.exceptions import PermissionDenied
        from .roles import ADMIN, WORKER
        if role(request.user) != ADMIN: raise PermissionDenied()
        users = get_user_model().objects.filter(groups__name=WORKER, is_active=True).distinct()
        return Response([{'id':u.id, 'username':u.username, 'display_name':user_label(u)} for u in users])
