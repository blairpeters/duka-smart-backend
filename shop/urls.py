from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView

from . import views

router = DefaultRouter()
router.register('products', views.ProductViewSet, basename='product')
router.register('sales', views.SaleViewSet, basename='sale')

urlpatterns = [
    path('auth/register/', views.RegisterView.as_view()),
    path('auth/login/', TokenObtainPairView.as_view()),
    path('auth/me/', views.MeView.as_view()),
    path('dashboard/', views.DashboardView.as_view()),
    path('attendants/', views.AttendantListCreateView.as_view()),
    path('mpesa/callback/', views.MpesaCallbackView.as_view()),
    path('', include(router.urls)),
]