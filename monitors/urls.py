from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views
from .views import MonitorViewSet, PingLogViewSet

router = DefaultRouter()
router.register(r'monitors', MonitorViewSet, basename='monitor')
router.register(r'logs', PingLogViewSet, basename='pinglog')

urlpatterns = [
    # Existing DRF API routes (/api/monitors/, /api/logs/, etc.)
    path('', include(router.urls)),

    # New multi-page HTML routes
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('monitors/<int:pk>/check-now/', views.check_now_page, name='check_now_page'),
    path('monitors/<int:pk>/page/', views.monitor_detail_page, name='monitor_detail'),
    path('incidents/', views.incidents_page, name='incidents_page'),
]