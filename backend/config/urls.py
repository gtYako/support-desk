from django.contrib import admin
from django.urls import path,include
from rest_framework.routers import DefaultRouter
from desk.views import TicketViewSet,CategoryViewSet
from desk.auth_api import RegisterView, LoginView, MeView, WorkersView
from rest_framework_simplejwt.views import TokenRefreshView
router=DefaultRouter()
router.register('tickets',TicketViewSet,basename='ticket')
router.register('categories',CategoryViewSet)
urlpatterns=[path('api/workers/',WorkersView.as_view()),path('api/register/',RegisterView.as_view()),path('api/token/',LoginView.as_view()),path('api/token/refresh/',TokenRefreshView.as_view()),path('api/me/',MeView.as_view()),path('admin/',admin.site.urls),path('api/',include(router.urls)),path('api-auth/',include('rest_framework.urls'))]
