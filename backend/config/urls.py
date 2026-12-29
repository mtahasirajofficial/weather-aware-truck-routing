from django.urls import path

# Import the views directly (not via include("routing.urls")) so serverless
# bundlers that trace imports, like Vercel's, ship the routing package.
from routing import views

urlpatterns = [
    path("api/health/", views.health),
    path("api/plan/", views.plan),
]
