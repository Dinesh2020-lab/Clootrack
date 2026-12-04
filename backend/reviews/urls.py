from django.urls import path
from . import views

urlpatterns = [
    path("health", views.health),
    path("status", views.status),
    path("import", views.import_reviews),
    path("dashboard", views.dashboard),
    path("themes/<str:theme>/reviews", views.theme_reviews),
    path("trends", views.trends),
    path("export/labels.csv", views.export_labels),
]
