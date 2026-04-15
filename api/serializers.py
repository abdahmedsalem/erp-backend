from rest_framework import serializers
from .models import (
    Societe, User, Produit, Client, Fournisseur, Banque,
    Vente, VenteItem, Facture,
    CaisseTransaction, BanqueTransaction,
    Depense, Revenue, Employe, SalairePayment, TransfertBancaire,
)


class SocieteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Societe
        fields = "__all__"


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = "__all__"


class ProduitSerializer(serializers.ModelSerializer):
    class Meta:
        model = Produit
        fields = "__all__"


class ClientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Client
        fields = "__all__"


class FournisseurSerializer(serializers.ModelSerializer):
    class Meta:
        model = Fournisseur
        fields = "__all__"


class BanqueSerializer(serializers.ModelSerializer):
    class Meta:
        model = Banque
        fields = "__all__"


# ----- Vente (nested items) -----------------------------------------------

class VenteItemSerializer(serializers.ModelSerializer):
    produit_nom = serializers.CharField(source="produit.nom", read_only=True)

    class Meta:
        model = VenteItem
        fields = ["id", "produit", "produit_nom", "quantite", "prix_unitaire", "total"]


class VenteItemWriteSerializer(serializers.Serializer):
    """Used inside VenteCreateSerializer to accept cart items."""
    produit = serializers.PrimaryKeyRelatedField(queryset=Produit.objects.all())
    quantite = serializers.DecimalField(max_digits=12, decimal_places=2)
    prix_unitaire = serializers.DecimalField(max_digits=12, decimal_places=2)


class VenteSerializer(serializers.ModelSerializer):
    items = VenteItemSerializer(many=True, read_only=True)
    client_nom = serializers.CharField(source="client.nom", read_only=True, default=None)
    banque_nom = serializers.CharField(source="banque.nom", read_only=True, default=None)
    numero_facture = serializers.CharField(source="facture.numero", read_only=True, default=None)

    class Meta:
        model = Vente
        fields = [
            "id", "client", "client_nom", "date",
            "montant_total", "montant_paye", "reste",
            "mode_paiement", "banque", "banque_nom",
            "items", "numero_facture",
        ]


class VenteCreateSerializer(serializers.Serializer):
    """
    Payload sent from the POS screen.
    """
    client = serializers.PrimaryKeyRelatedField(
        queryset=Client.objects.all(), required=False, allow_null=True
    )
    items = VenteItemWriteSerializer(many=True)
    montant_paye = serializers.DecimalField(max_digits=12, decimal_places=2)
    mode_paiement = serializers.ChoiceField(choices=["especes", "banque"])
    banque = serializers.PrimaryKeyRelatedField(
        queryset=Banque.objects.all(), required=False, allow_null=True
    )


# ----- Facture -------------------------------------------------------------

class FactureItemSerializer(serializers.ModelSerializer):
    produit_nom = serializers.CharField(source="produit.nom", read_only=True)

    class Meta:
        model = VenteItem
        fields = ["id", "produit", "produit_nom", "quantite", "prix_unitaire", "total"]


class FactureSerializer(serializers.ModelSerializer):
    client_nom = serializers.CharField(source="client.nom", read_only=True, default=None)
    client_telephone = serializers.CharField(source="client.telephone", read_only=True, default=None)
    items = serializers.SerializerMethodField()

    class Meta:
        model = Facture
        fields = [
            "id", "numero", "date", "client", "client_nom", "client_telephone",
            "vente", "montant", "paye", "items",
        ]

    def get_items(self, obj):
        return FactureItemSerializer(obj.vente.items.all(), many=True).data


# ----- Caisse / Banque Transactions ----------------------------------------

class CaisseTransactionSerializer(serializers.ModelSerializer):
    client_fournisseur = serializers.SerializerMethodField()

    class Meta:
        model = CaisseTransaction
        fields = [
            "id", "date", "description", "entree", "sortie",
            "solde_apres", "related_type", "related_id",
            "client_fournisseur",
        ]

    def get_client_fournisseur(self, obj):
        if obj.related_type == "vente" and obj.related_id:
            from .models import Vente
            try:
                vente = Vente.objects.select_related("client").get(pk=obj.related_id)
                return vente.client.nom if vente.client else None
            except Vente.DoesNotExist:
                return None
        if obj.related_type == "client" and obj.related_id:
            from .models import Client
            try:
                return Client.objects.get(pk=obj.related_id).nom
            except Client.DoesNotExist:
                return None
        if obj.related_type == "fournisseur" and obj.related_id:
            from .models import Fournisseur
            try:
                return Fournisseur.objects.get(pk=obj.related_id).nom
            except Fournisseur.DoesNotExist:
                return None
        if obj.related_type == "salaire" and obj.related_id:
            from .models import SalairePayment
            try:
                p = SalairePayment.objects.select_related("employe").get(pk=obj.related_id)
                return p.employe.nom
            except SalairePayment.DoesNotExist:
                return None
        if obj.related_type in ("depot_banque", "retrait_banque") and obj.related_id:
            from .models import Banque
            try:
                return Banque.objects.get(pk=obj.related_id).nom
            except Banque.DoesNotExist:
                return None
        return None


class BanqueTransactionSerializer(serializers.ModelSerializer):
    banque_nom = serializers.CharField(source="banque.nom", read_only=True)

    class Meta:
        model = BanqueTransaction
        fields = "__all__"


# ----- Depense / Revenue ---------------------------------------------------

class DepenseSerializer(serializers.ModelSerializer):
    banque_nom = serializers.CharField(source="banque.nom", read_only=True, default=None)

    class Meta:
        model = Depense
        fields = "__all__"


class RevenueSerializer(serializers.ModelSerializer):
    banque_nom = serializers.CharField(source="banque.nom", read_only=True, default=None)

    class Meta:
        model = Revenue
        fields = "__all__"


# ----- Employe / Salaire ---------------------------------------------------

class SalairePaymentSerializer(serializers.ModelSerializer):
    employe_nom = serializers.CharField(source="employe.nom", read_only=True)
    banque_nom = serializers.CharField(source="banque.nom", read_only=True, default=None)

    class Meta:
        model = SalairePayment
        fields = "__all__"


class EmployeSerializer(serializers.ModelSerializer):
    paiements = SalairePaymentSerializer(many=True, read_only=True)
    total_paye = serializers.SerializerMethodField()

    class Meta:
        model = Employe
        fields = [
            "id", "nom", "telephone", "salaire_fixe",
            "created_at", "paiements", "total_paye",
        ]

    def get_total_paye(self, obj):
        return sum(p.montant for p in obj.paiements.all())


# ----- Transfert Bancaire --------------------------------------------------

class TransfertBancaireSerializer(serializers.ModelSerializer):
    de_banque_nom = serializers.CharField(source="de_banque.nom", read_only=True)
    vers_banque_nom = serializers.CharField(source="vers_banque.nom", read_only=True)

    class Meta:
        model = TransfertBancaire
        fields = "__all__"
