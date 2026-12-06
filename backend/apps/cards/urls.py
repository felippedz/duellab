from rest_framework.routers import DefaultRouter

from .views import CardViewSet, PointListViewSet

router = DefaultRouter()
router.register("cards", CardViewSet, basename="card")
router.register("point-lists", PointListViewSet, basename="pointlist")
urlpatterns = router.urls
