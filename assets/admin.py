from django.contrib import admin
from .models import MediaAsset, BulkUpload


@admin.register(MediaAsset)
class MediaAssetAdmin(admin.ModelAdmin):
    list_display = ('id', 'alt_text', 'media_type', 'width', 'height',
                    'savings', 'created_at')
    list_filter = ('media_type',)
    readonly_fields = ('media_type', 'width', 'height', 'original_size',
                       'compressed_size', 'created_at')

    def savings(self, obj):
        if obj.original_size and obj.compressed_size:
            saved = obj.original_size - obj.compressed_size
            pct = (saved / obj.original_size) * 100
            return f"{saved/1024:.0f} KB saved ({pct:.0f}%)"
        return "—"
    savings.short_description = "Compression"


@admin.register(BulkUpload)
class BulkUploadAdmin(admin.ModelAdmin):
    list_display = ('id', 'notes', 'files_processed', 'files_failed',
                    'total_savings', 'created_at')
    readonly_fields = ('files_processed', 'files_failed',
                       'total_original_kb', 'total_compressed_kb', 'created_at')

    def total_savings(self, obj):
        if obj.total_original_kb and obj.total_compressed_kb:
            saved_kb = obj.total_original_kb - obj.total_compressed_kb
            pct = (saved_kb / obj.total_original_kb) * 100
            return f"{saved_kb/1024:.1f} MB saved ({pct:.0f}%)"
        return "—"
    total_savings.short_description = "Total compression"