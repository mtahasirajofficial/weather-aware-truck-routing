from datetime import datetime, timedelta, timezone

from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .planner import plan_trip
from .services import ServiceError


class PlanRequest(serializers.Serializer):
    origin = serializers.CharField(max_length=200)
    destination = serializers.CharField(max_length=200)
    departure = serializers.DateTimeField()
    load_lb = serializers.FloatField(min_value=0, max_value=200_000)
    interval_mi = serializers.ChoiceField(choices=[10, 25, 50], default=25)

    def validate_departure(self, value):
        now = datetime.now(timezone.utc)
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        if value < now - timedelta(hours=1):
            raise serializers.ValidationError("Departure must be now or later.")
        if value > now + timedelta(days=14):
            raise serializers.ValidationError("Forecasts only go about 14 days ahead.")
        return value


@api_view(["GET"])
def health(request):
    return Response({"ok": True})


@api_view(["POST"])
def plan(request):
    req = PlanRequest(data=request.data)
    req.is_valid(raise_exception=True)
    d = req.validated_data
    try:
        result = plan_trip(d["origin"], d["destination"], d["departure"], d["load_lb"], float(d["interval_mi"]))
    except ServiceError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
    return Response(result)
