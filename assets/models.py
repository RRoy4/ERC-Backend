from django.db import models
from django.core.files.base import ContentFile
from django.conf import settings
from PIL import Image
import os
import shutil
import subprocess
import zipfile

MAX_WIDTH = 2000

IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp'}
VIDEO_EXTENSIONS = {'.gif', '.mp4', '.mov', '.webm', '.avi', '.mkv'}
ALLOWED_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS


def find_ffmpeg():
    system = shutil.which('ffmpeg')
    if system:
        return system
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def media_upload_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    folder = 'videos' if ext in VIDEO_EXTENSIONS else 'images'
    return f'{folder}/{filename}'


class MediaAsset(models.Model):
    file = models.FileField(upload_to=media_upload_path)
    alt_text = models.CharField(max_length=255, blank=True)
    category = models.CharField(max_length=50, blank=True)

    media_type = models.CharField(max_length=10, blank=True)
    width = models.IntegerField(null=True, blank=True)
    height = models.IntegerField(null=True, blank=True)
    original_size = models.IntegerField(null=True, blank=True)
    compressed_size = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.alt_text or os.path.basename(self.file.name) or f"Asset {self.id}"

    @property
    def url(self):
        return self.file.url

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        super().save(*args, **kwargs)
        if is_new and self.file:
            self._process()

    def _process(self):
        path = self.file.path
        self.original_size = os.path.getsize(path)
        ext = os.path.splitext(self.file.name)[1].lower()

        if ext in VIDEO_EXTENSIONS:
            self.media_type = 'video'
            try:
                self._compress_video(path)
            except Exception as e:
                print(f"Video compression failed for {path}: {e}")
                self.compressed_size = os.path.getsize(self.file.path)
        else:
            self.media_type = 'image'
            self._compress_image(path)
            self.compressed_size = os.path.getsize(self.file.path)

        super().save(update_fields=[
            'file', 'media_type', 'width', 'height',
            'original_size', 'compressed_size',
        ])

    def _compress_image(self, path):
        img = Image.open(path)
        fmt = img.format
        self.width, self.height = img.size

        if img.mode in ('RGBA', 'P') and fmt == 'JPEG':
            img = img.convert('RGB')

        if img.width > MAX_WIDTH:
            ratio = MAX_WIDTH / img.width
            img = img.resize((MAX_WIDTH, int(img.height * ratio)), Image.LANCZOS)
            self.width, self.height = img.size

        save_kwargs = {'optimize': True}
        if fmt == 'JPEG':
            save_kwargs['quality'] = 85
            save_kwargs['progressive'] = True

        img.save(path, format=fmt, **save_kwargs)

    def _compress_video(self, src_path):
        try:
            with Image.open(src_path) as probe:
                self.width, self.height = probe.size
        except Exception:
            pass

        final_name = os.path.splitext(self.file.name)[0] + '.mp4'
        final_path = os.path.join(settings.MEDIA_ROOT, final_name)
        temp_path = final_path + '.tmp.mp4'

        result = subprocess.run(
            [
                find_ffmpeg(),
                '-i', src_path,
                '-movflags', 'faststart',
                '-pix_fmt', 'yuv420p',
                '-vf', f"scale='min({MAX_WIDTH},iw)':-2",
                '-c:v', 'libx264',
                '-crf', '28',
                '-preset', 'medium',
                '-c:a', 'aac',
                '-b:a', '128k',
                '-y',
                temp_path,
            ],
            capture_output=True,
            timeout=300,
        )

        if result.returncode != 0:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            err = result.stderr.decode('utf-8', errors='ignore')[:300]
            raise RuntimeError(f"ffmpeg failed: {err}")

        if os.path.exists(src_path):
            os.remove(src_path)
        os.replace(temp_path, final_path)

        self.file.name = final_name
        self.compressed_size = os.path.getsize(final_path)


class BulkUpload(models.Model):
    zip_file = models.FileField(
        upload_to='uploads/zips/',
        help_text="A .zip containing images, gifs and/or videos. Subfolders are fine."
    )
    notes = models.CharField(max_length=255, blank=True)
    category = models.CharField(max_length=50, blank=True,
                                help_text="Applied to every file in this zip, e.g. 'gallery'.")

    files_processed = models.IntegerField(default=0)
    files_failed = models.IntegerField(default=0)
    total_original_kb = models.IntegerField(default=0)
    total_compressed_kb = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Bulk Upload"

    def __str__(self):
        return f"{self.notes or f'Bulk upload {self.id}'} ({self.files_processed} files)"

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        super().save(*args, **kwargs)
        if is_new and self.zip_file:
            self._process()

    def _process(self):
        processed = failed = total_original = total_compressed = 0

        with zipfile.ZipFile(self.zip_file.path) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                if (info.filename.startswith('__MACOSX/')
                        or os.path.basename(info.filename).startswith('.')):
                    continue
                ext = os.path.splitext(info.filename)[1].lower()
                if ext not in ALLOWED_EXTENSIONS:
                    continue

                asset = None
                try:
                    file_data = zf.read(info)
                    filename = os.path.basename(info.filename)
                    asset = MediaAsset(category=self.category)
                    asset.file.save(filename, ContentFile(file_data), save=True)
                    processed += 1
                    total_original += asset.original_size or 0
                    total_compressed += asset.compressed_size or 0
                except Exception:
                    failed += 1
                    if asset and asset.pk:
                        asset.delete()

        self.files_processed = processed
        self.files_failed = failed
        self.total_original_kb = total_original // 1024
        self.total_compressed_kb = total_compressed // 1024
        super().save(update_fields=['files_processed', 'files_failed',
                                    'total_original_kb', 'total_compressed_kb'])