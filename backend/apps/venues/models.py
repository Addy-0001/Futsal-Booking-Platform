from django.db import models
from django.utils.text import slugify


class Venue(models.Model):
    """Minimal venue so per-venue RBAC has something to hang off.

    F02 extends this with sports, courts, and the multi-court conflict graph.
    Keep this lean until then.
    """

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    city = models.CharField(max_length=80, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or "venue"
            slug, n = base, 2
            while Venue.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, n = f"{base}-{n}", n + 1
            self.slug = slug
        super().save(*args, **kwargs)
