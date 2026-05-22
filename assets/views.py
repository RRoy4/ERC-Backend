from rest_framework import generics
from .models import MediaAsset
from .serializers import MediaAssetSerializer


class MediaAssetListView(generics.ListAPIView):
    serializer_class = MediaAssetSerializer

    def get_queryset(self):
        qs = MediaAsset.objects.all().order_by('-created_at')
        media_type = self.request.query_params.get('type')
        if media_type in ('image', 'video'):
            qs = qs.filter(media_type=media_type)
        category = self.request.query_params.get('category')
        if category:
            qs = qs.filter(category=category)
        return qs


class MediaAssetDetailView(generics.RetrieveAPIView):
    queryset = MediaAsset.objects.all()
    serializer_class = MediaAssetSerializer