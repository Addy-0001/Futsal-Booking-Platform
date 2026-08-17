from django.contrib import admin

from .models import Court, OpeningHours, Sport, Venue


class OpeningHoursInline(admin.TabularInline):
    model = OpeningHours
    extra = 0


class CourtInline(admin.TabularInline):
    model = Court
    extra = 0
    fields = ("name", "sport", "format", "parent", "is_bookable", "is_active", "sort_order")


@admin.register(Sport)
class SportAdmin(admin.ModelAdmin):
    list_display = ("name", "default_slot_minutes", "is_active")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Venue)
class VenueAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "is_active")
    search_fields = ("name", "slug", "city")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [OpeningHoursInline, CourtInline]


@admin.register(Court)
class CourtAdmin(admin.ModelAdmin):
    list_display = ("name", "venue", "sport", "format", "parent", "is_bookable", "is_active")
    list_filter = ("venue", "sport", "is_bookable", "is_active")
    search_fields = ("name", "venue__name")
