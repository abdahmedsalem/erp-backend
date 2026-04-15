from django.contrib import admin
from .models import (
    Societe, User, Produit, Client, Fournisseur, Banque,
    Vente, VenteItem, Facture,
    CaisseTransaction, BanqueTransaction,
    Depense, Revenue, Employe, SalairePayment, TransfertBancaire,
)


@admin.register(Societe)
class SocieteAdmin(admin.ModelAdmin):
    list_display = ["nom", "telephone", "email"]


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ["username", "is_admin", "created_at"]


@admin.register(Produit)
class ProduitAdmin(admin.ModelAdmin):
    list_display = ["nom", "prix_achat", "prix_vente", "quantite", "date_expiration", "is_initial"]
    list_filter = ["is_initial", "date_expiration"]
    search_fields = ["nom"]


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ["nom", "telephone", "solde"]
    search_fields = ["nom", "telephone"]


@admin.register(Fournisseur)
class FournisseurAdmin(admin.ModelAdmin):
    list_display = ["nom", "telephone", "dettes"]
    search_fields = ["nom", "telephone"]


@admin.register(Banque)
class BanqueAdmin(admin.ModelAdmin):
    list_display = ["nom", "solde"]


class VenteItemInline(admin.TabularInline):
    model = VenteItem
    extra = 0
    readonly_fields = ["produit", "quantite", "prix_unitaire", "total"]


@admin.register(Vente)
class VenteAdmin(admin.ModelAdmin):
    list_display = ["id", "client", "date", "montant_total", "montant_paye", "reste", "mode_paiement"]
    list_filter = ["mode_paiement", "date"]
    inlines = [VenteItemInline]


@admin.register(Facture)
class FactureAdmin(admin.ModelAdmin):
    list_display = ["numero", "date", "client", "montant", "paye"]
    list_filter = ["date"]
    search_fields = ["numero"]


@admin.register(CaisseTransaction)
class CaisseTransactionAdmin(admin.ModelAdmin):
    list_display = ["date", "description", "entree", "sortie", "solde_apres"]
    list_filter = ["date", "related_type"]


@admin.register(BanqueTransaction)
class BanqueTransactionAdmin(admin.ModelAdmin):
    list_display = ["banque", "date", "description", "entree", "sortie", "solde_apres"]
    list_filter = ["banque", "date"]


@admin.register(Depense)
class DepenseAdmin(admin.ModelAdmin):
    list_display = ["type", "montant", "mode_paiement", "date"]
    list_filter = ["type", "mode_paiement", "date"]


@admin.register(Revenue)
class RevenueAdmin(admin.ModelAdmin):
    list_display = ["nom", "montant", "mode_paiement", "date"]
    list_filter = ["mode_paiement", "date"]


@admin.register(Employe)
class EmployeAdmin(admin.ModelAdmin):
    list_display = ["nom", "telephone", "salaire_fixe"]
    search_fields = ["nom"]


@admin.register(SalairePayment)
class SalairePaymentAdmin(admin.ModelAdmin):
    list_display = ["employe", "montant", "date", "mode_paiement"]
    list_filter = ["date", "mode_paiement"]


@admin.register(TransfertBancaire)
class TransfertBancaireAdmin(admin.ModelAdmin):
    list_display = ["de_banque", "vers_banque", "montant", "date"]
    list_filter = ["date"]
