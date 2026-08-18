from rest_framework import serializers

from .models import Court, OpeningHours, Sport, Venue


class SportSerializer(serializers.ModelSerializer):
    class Meta:
        model = Sport
        fields = ("id", "name", "slug", "default_slot_minutes")


class OpeningHoursSerializer(serializers.ModelSerializer):
    weekday_name = serializers.CharField(source="get_weekday_display", read_only=True)

    class Meta:
        model = OpeningHours
        fields = ("weekday", "weekday_name", "opens_at", "closes_at")


class CourtSerializer(serializers.ModelSerializer):
    sport_name = serializers.CharField(source="sport.name", read_only=True)
    sport_slug = serializers.CharField(source="sport.slug", read_only=True)
    booking_minutes = serializers.IntegerField(read_only=True)
    # Named so the UI can explain why a slot is gone.
    shares_space_with = serializers.SerializerMethodField()

    class Meta:
        model = Court
        fields = (
            "id",
            "name",
            "format",
            "sport",
            "sport_name",
            "sport_slug",
            "parent",
            "booking_minutes",
            "slot_minutes",
            "is_bookable",
            "is_active",
            "sort_order",
            "shares_space_with",
        )

    def get_shares_space_with(self, obj):
        return sorted(obj.family_ids() - {obj.pk})


class VenueListSerializer(serializers.ModelSerializer):
    sports = serializers.SerializerMethodField()
    image = serializers.ImageField(read_only=True)
    rating = serializers.SerializerMethodField()

    class Meta:
        model = Venue
        fields = ("id", "name", "slug", "city", "address", "image", "sports", "rating")

    def get_sports(self, obj):
        return sorted({c.sport.name for c in obj.courts.all() if c.is_active})

    def get_rating(self, obj):
        """Average and count over published reviews. Drives discovery, so it
        rides along with the list rather than needing a call per venue."""
        from apps.reviews.models import venue_rating

        return venue_rating(obj)


class VenueDetailSerializer(VenueListSerializer):
    courts = serializers.SerializerMethodField()
    hours = OpeningHoursSerializer(many=True, read_only=True)
    addons = serializers.SerializerMethodField()

    class Meta(VenueListSerializer.Meta):
        fields = VenueListSerializer.Meta.fields + (
            "description",
            "phone",
            "courts",
            "hours",
            "addons",
        )

    def get_courts(self, obj):
        courts = [c for c in obj.courts.all() if c.is_active]
        return CourtSerializer(courts, many=True).data

    def get_addons(self, obj):
        """Bibs, boots, water. Sent with the venue so the picker can offer them
        without a second round trip; `sport` says which bookings each applies to."""
        from apps.addons.serializers import AddOnSerializer

        active = [a for a in obj.addons.all() if a.is_active]
        return AddOnSerializer(active, many=True).data


class CourtWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Court
        fields = (
            "id",
            "name",
            "format",
            "sport",
            "parent",
            "slot_minutes",
            "is_bookable",
            "is_active",
            "sort_order",
        )

    def validate(self, attrs):
        venue = self.context["venue"]
        parent = attrs.get("parent") or getattr(self.instance, "parent", None)
        if parent and parent.venue_id != venue.id:
            raise serializers.ValidationError(
                {"parent": "Parent court must belong to the same venue."}
            )
        return attrs

    def create(self, validated):
        return Court.objects.create(venue=self.context["venue"], **validated)
