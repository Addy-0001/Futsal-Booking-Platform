from django.contrib import admin

from .models import BlockedSlot, Booking


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("start_at", "end_at", "court", "who", "status", "source")
    list_filter = ("status", "source", "court__venue")
    search_fields = ("guest_name", "guest_phone", "user__phone", "user__full_name")
    date_hierarchy = "start_at"
    autocomplete_fields = ("court", "user")


@admin.register(BlockedSlot)
class BlockedSlotAdmin(admin.ModelAdmin):
    list_display = ("start_at", "end_at", "court", "reason")
    list_filter = ("court__venue",)
    autocomplete_fields = ("court",)
