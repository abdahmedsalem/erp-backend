from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r"societe", views.SocieteViewSet, basename="societe")
router.register(r"users", views.UserViewSet, basename="users")
router.register(r"produits", views.ProduitViewSet, basename="produits")
router.register(r"clients", views.ClientViewSet, basename="clients")
router.register(r"fournisseurs", views.FournisseurViewSet, basename="fournisseurs")
router.register(r"ventes", views.VenteViewSet, basename="ventes")
router.register(r"factures", views.FactureViewSet, basename="factures")
router.register(r"caisse", views.CaisseViewSet, basename="caisse")
router.register(r"banques", views.BanqueViewSet, basename="banques")
router.register(r"depenses", views.DepenseViewSet, basename="depenses")
router.register(r"revenus", views.RevenueViewSet, basename="revenus")
router.register(r"employes", views.EmployeViewSet, basename="employes")
router.register(r"rapports", views.RapportViewSet, basename="rapports")

urlpatterns = [
    path("", include(router.urls)),
]
