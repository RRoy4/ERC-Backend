from django.urls import path
from .views import MediaAssetListView, MediaAssetDetailView

urlpatterns = [
    path('media/', MediaAssetListView.as_view(), name='media-list'),
    path('media/<int:pk>/', MediaAssetDetailView.as_view(), name='media-detail'),
]