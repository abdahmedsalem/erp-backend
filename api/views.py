from decimal import Decimal
from datetime import datetime

from django.db import transaction
from django.db.models import Sum, Q, F
from django.utils import timezone

from rest_framework import viewsets, status, serializers as drf_serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import (
    Societe, User, Produit, Client, Fournisseur, Banque,
    Vente, VenteItem, Facture,
    CaisseTransaction, BanqueTransaction,
    Depense, Revenue, Employe, SalairePayment, TransfertBancaire,
)
from .serializers import (
    SocieteSerializer, UserSerializer, ProduitSerializer,
    ClientSerializer, FournisseurSerializer, BanqueSerializer,
    VenteSerializer, VenteCreateSerializer,
    FactureSerializer, CaisseTransactionSerializer,
    BanqueTransactionSerializer, DepenseSerializer, RevenueSerializer,
    EmployeSerializer, SalairePaymentSerializer, TransfertBancaireSerializer,
)


# ===========================================================================
# Helpers
# ===========================================================================

def _get_caisse_solde():
    """Current cash register balance from the latest transaction."""
    last = CaisseTransaction.objects.order_by("-date", "-pk").first()
    return last.solde_apres if last else Decimal("0")


def _create_caisse_tx(description, entree=Decimal("0"), sortie=Decimal("0"),
                      related_type="", related_id=None, date=None):
    current = _get_caisse_solde()
    solde = current + entree - sortie
    if solde < 0:
        raise drf_serializers.ValidationError({
            "detail": (
                f"Solde caisse insuffisant. Disponible: {current} MRU, "
                f"requis: {sortie} MRU."
            )
        })
    return CaisseTransaction.objects.create(
        date=date or timezone.now(),
        description=description,
        entree=entree,
        sortie=sortie,
        solde_apres=solde,
        related_type=related_type,
        related_id=related_id,
    )


def _create_banque_tx(banque, description, entree=Decimal("0"), sortie=Decimal("0"),
                      date=None, related_type="", related_id=None):
    new_solde = banque.solde + entree - sortie
    if new_solde < 0:
        raise drf_serializers.ValidationError({
            "detail": (
                f"Solde bancaire insuffisant ({banque.nom}). "
                f"Disponible: {banque.solde} MRU, requis: {sortie} MRU."
            )
        })
    banque.solde = new_solde
    banque.save(update_fields=["solde"])
    return BanqueTransaction.objects.create(
        banque=banque,
        date=date or timezone.now(),
        description=description,
        entree=entree,
        sortie=sortie,
        solde_apres=banque.solde,
        related_type=related_type,
        related_id=related_id,
    )


def _parse_date_range(request):
    """Extract date_from / date_to query params. Returns (start, end) or (None, None)."""
    date_from = request.query_params.get("date_from")
    date_to = request.query_params.get("date_to")
    start = end = None
    if date_from:
        start = datetime.fromisoformat(date_from)
        if timezone.is_naive(start):
            start = timezone.make_aware(start)
    if date_to:
        end = datetime.fromisoformat(date_to)
        if timezone.is_naive(end):
            end = timezone.make_aware(end)
        # Include full day
        end = end.replace(hour=23, minute=59, second=59)
    return start, end


# ===========================================================================
# Societe (singleton)
# ===========================================================================
class SocieteViewSet(viewsets.ViewSet):
    """GET / PUT only - singleton company info."""

    def list(self, request):
        obj, _ = Societe.objects.get_or_create(pk=1)
        return Response(SocieteSerializer(obj).data)

    def update(self, request, pk=None):
        obj, _ = Societe.objects.get_or_create(pk=1)
        ser = SocieteSerializer(obj, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)


# ===========================================================================
# Users
# ===========================================================================
class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all().order_by("username")
    serializer_class = UserSerializer

    @action(detail=False, methods=["post"])
    def login(self, request):
        username = request.data.get("username", "")
        pin = request.data.get("pin", "")
        try:
            user = User.objects.get(username=username, pin=pin)
        except User.DoesNotExist:
            return Response(
                {"detail": "Identifiants invalides."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        return Response(UserSerializer(user).data)


# ===========================================================================
# Produit (Stock)
# ===========================================================================
class ProduitViewSet(viewsets.ModelViewSet):
    queryset = Produit.objects.all()
    serializer_class = ProduitSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        search = self.request.query_params.get("search")
        if search:
            qs = qs.filter(nom__icontains=search)
        return qs

    @action(detail=False, methods=["get"])
    def expired(self, request):
        today = timezone.now().date()
        qs = Produit.objects.filter(date_expiration__lte=today, quantite__gt=0)
        return Response(ProduitSerializer(qs, many=True).data)


# ===========================================================================
# Client
# ===========================================================================
class ClientViewSet(viewsets.ModelViewSet):
    queryset = Client.objects.all()
    serializer_class = ClientSerializer

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def pay_dette(self, request, pk=None):
        """Client pays part/all of their debt."""
        client = self.get_object()
        montant = Decimal(str(request.data.get("montant", 0)))
        mode = request.data.get("mode_paiement", "especes")
        banque_id = request.data.get("banque")

        if montant <= 0:
            return Response({"detail": "Montant invalide."}, status=400)
        if mode == "banque" and not banque_id:
            return Response({"detail": "Veuillez choisir une banque."}, status=400)
        if montant > client.solde:
            montant = client.solde

        client.solde -= montant
        client.save(update_fields=["solde"])

        desc = f"Paiement dette client: {client.nom}"
        if mode == "especes":
            _create_caisse_tx(desc, entree=montant, related_type="client", related_id=client.pk)
        elif mode == "banque" and banque_id:
            try:
                banque = Banque.objects.get(pk=banque_id)
            except Banque.DoesNotExist:
                return Response({"detail": "Banque introuvable."}, status=400)
            _create_banque_tx(banque, desc, entree=montant, related_type="client", related_id=client.pk)

        return Response(ClientSerializer(client).data)

    @action(detail=True, methods=["get"])
    def releve(self, request, pk=None):
        """Statement: all ventes + dette payments for this client."""
        client = self.get_object()
        ventes = Vente.objects.filter(client=client).order_by("-date")
        caisse_txs = CaisseTransaction.objects.filter(
            related_type="client", related_id=client.pk
        ).order_by("-date")
        banque_txs = BanqueTransaction.objects.filter(
            related_type="client", related_id=client.pk
        ).order_by("-date")

        # Calculate summary
        total_ventes = sum(v.montant_total for v in ventes)
        total_paiements_caisse = sum(t.entree for t in caisse_txs)
        total_paiements_banque = sum(t.entree for t in banque_txs)
        total_paiements = total_paiements_caisse + total_paiements_banque

        from .serializers import VenteSerializer
        return Response({
            "client": ClientSerializer(client).data,
            "ventes": VenteSerializer(ventes, many=True).data,
            "paiements_caisse": CaisseTransactionSerializer(caisse_txs, many=True).data,
            "paiements_banque": BanqueTransactionSerializer(banque_txs, many=True).data,
            "summary": {
                "total_ventes": total_ventes,
                "total_paiements": total_paiements,
                "solde": client.solde,
            },
        })


# ===========================================================================
# Fournisseur
# ===========================================================================
class FournisseurViewSet(viewsets.ModelViewSet):
    queryset = Fournisseur.objects.all()
    serializer_class = FournisseurSerializer

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def pay_fournisseur(self, request, pk=None):
        fournisseur = self.get_object()
        montant = Decimal(str(request.data.get("montant", 0)))
        mode = request.data.get("mode_paiement", "especes")
        banque_id = request.data.get("banque")

        if montant <= 0:
            return Response({"detail": "Montant invalide."}, status=400)
        if mode == "banque" and not banque_id:
            return Response({"detail": "Veuillez choisir une banque."}, status=400)
        if montant > fournisseur.dettes:
            montant = fournisseur.dettes

        fournisseur.dettes -= montant
        fournisseur.save(update_fields=["dettes"])

        desc = f"Paiement fournisseur: {fournisseur.nom}"
        if mode == "especes":
            _create_caisse_tx(desc, sortie=montant, related_type="fournisseur", related_id=fournisseur.pk)
        elif mode == "banque" and banque_id:
            try:
                banque = Banque.objects.get(pk=banque_id)
            except Banque.DoesNotExist:
                return Response({"detail": "Banque introuvable."}, status=400)
            _create_banque_tx(banque, desc, sortie=montant, related_type="fournisseur", related_id=fournisseur.pk)

        return Response(FournisseurSerializer(fournisseur).data)

    @action(detail=True, methods=["get"])
    def releve(self, request, pk=None):
        fournisseur = self.get_object()
        caisse_txs = CaisseTransaction.objects.filter(
            related_type="fournisseur", related_id=fournisseur.pk
        ).order_by("-date")
        banque_txs = BanqueTransaction.objects.filter(
            related_type="fournisseur", related_id=fournisseur.pk
        ).order_by("-date")

        total_paiements_caisse = sum(t.sortie for t in caisse_txs)
        total_paiements_banque = sum(t.sortie for t in banque_txs)

        return Response({
            "fournisseur": FournisseurSerializer(fournisseur).data,
            "paiements_caisse": CaisseTransactionSerializer(caisse_txs, many=True).data,
            "paiements_banque": BanqueTransactionSerializer(banque_txs, many=True).data,
            "summary": {
                "total_paiements": total_paiements_caisse + total_paiements_banque,
                "dettes": fournisseur.dettes,
            },
        })


# ===========================================================================
# Vente (POS)
# ===========================================================================
class VenteViewSet(viewsets.ModelViewSet):
    queryset = Vente.objects.prefetch_related("items", "items__produit").select_related("client", "banque")
    serializer_class = VenteSerializer
    http_method_names = ["get", "post", "head", "options"]

    def get_serializer_class(self):
        if self.action == "create":
            return VenteCreateSerializer
        return VenteSerializer

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        ser = VenteCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data

        client = d.get("client")
        montant_paye = d["montant_paye"]
        mode = d["mode_paiement"]
        banque = d.get("banque")
        items_data = d["items"]

        # Validate: cart must not be empty
        if not items_data:
            return Response(
                {"detail": "Le panier est vide."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate: bank mode requires bank selection
        if mode == "banque" and not banque:
            return Response(
                {"detail": "Veuillez choisir une banque."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Calculate total
        montant_total = Decimal("0")
        for item in items_data:
            montant_total += item["quantite"] * item["prix_unitaire"]

        reste = montant_total - montant_paye
        if reste < 0:
            reste = Decimal("0")

        # Validate: debt requires a client
        if reste > 0 and not client:
            return Response(
                {"detail": "Un client est requis pour une vente avec dette."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate stock availability
        for item in items_data:
            produit = item["produit"]
            produit.refresh_from_db()
            if item["quantite"] > produit.quantite:
                return Response(
                    {"detail": f"Stock insuffisant pour {produit.nom}. Disponible: {produit.quantite}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        # Create vente
        vente = Vente.objects.create(
            client=client,
            montant_total=montant_total,
            montant_paye=montant_paye,
            reste=reste,
            mode_paiement=mode,
            banque=banque if mode == "banque" else None,
        )

        # Create items and update stock
        for item in items_data:
            produit = item["produit"]
            qty = item["quantite"]
            prix = item["prix_unitaire"]
            VenteItem.objects.create(
                vente=vente,
                produit=produit,
                quantite=qty,
                prix_unitaire=prix,
                total=qty * prix,
            )
            produit.quantite = F("quantite") - qty
            produit.save(update_fields=["quantite"])

        # Auto-create facture
        Facture.objects.create(
            date=vente.date,
            client=client,
            vente=vente,
            montant=montant_total,
            paye=montant_paye,
        )

        # Update client debt if any
        if reste > 0 and client:
            client.solde = F("solde") + reste
            client.save(update_fields=["solde"])

        # Financial transactions
        if mode == "especes":
            _create_caisse_tx(
                f"Vente #{vente.pk}",
                entree=montant_paye,
                related_type="vente",
                related_id=vente.pk,
            )
        elif mode == "banque" and banque:
            _create_banque_tx(
                banque,
                f"Vente #{vente.pk}",
                entree=montant_paye,
            )

        # Refresh and return
        vente.refresh_from_db()
        return Response(
            VenteSerializer(vente).data,
            status=status.HTTP_201_CREATED,
        )


# ===========================================================================
# Facture
# ===========================================================================
class FactureViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Facture.objects.select_related("client", "vente").prefetch_related("vente__items", "vente__items__produit")
    serializer_class = FactureSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        start, end = _parse_date_range(self.request)
        if start:
            qs = qs.filter(date__gte=start)
        if end:
            qs = qs.filter(date__lte=end)
        client_id = self.request.query_params.get("client")
        if client_id:
            qs = qs.filter(client_id=client_id)
        return qs


# ===========================================================================
# Caisse
# ===========================================================================
class CaisseViewSet(viewsets.ViewSet):

    def list(self, request):
        """List caisse transactions with optional date filter."""
        qs = CaisseTransaction.objects.all()
        start, end = _parse_date_range(request)
        if start:
            qs = qs.filter(date__gte=start)
        if end:
            qs = qs.filter(date__lte=end)
        return Response({
            "solde": _get_caisse_solde(),
            "transactions": CaisseTransactionSerializer(qs, many=True).data,
        })

    @action(detail=False, methods=["get"])
    def solde(self, request):
        return Response({"solde": _get_caisse_solde()})

    @action(detail=False, methods=["post"])
    @transaction.atomic
    def depot_banque(self, request):
        """Deposit cash from caisse into a bank account."""
        montant = Decimal(str(request.data.get("montant", 0)))
        banque_id = request.data.get("banque")
        note = request.data.get("note", "")

        if montant <= 0:
            return Response({"detail": "Montant invalide."}, status=400)

        try:
            banque = Banque.objects.get(pk=banque_id)
        except Banque.DoesNotExist:
            return Response({"detail": "Banque introuvable."}, status=400)

        _create_caisse_tx(
            f"Depot en banque: {banque.nom}" + (f" - {note}" if note else ""),
            sortie=montant,
            related_type="depot_banque",
            related_id=banque.pk,
        )
        _create_banque_tx(
            banque,
            f"Depot depuis caisse" + (f" - {note}" if note else ""),
            entree=montant,
        )

        return Response({"solde_caisse": _get_caisse_solde(), "solde_banque": banque.solde})

    @action(detail=False, methods=["get"])
    def rapport(self, request):
        """Summary of caisse: total entrees, total sorties, solde."""
        qs = CaisseTransaction.objects.all()
        start, end = _parse_date_range(request)
        if start:
            qs = qs.filter(date__gte=start)
        if end:
            qs = qs.filter(date__lte=end)
        agg = qs.aggregate(
            total_entrees=Sum("entree"),
            total_sorties=Sum("sortie"),
        )
        total_entrees = agg["total_entrees"] or 0
        total_sorties = agg["total_sorties"] or 0
        return Response({
            "total_entrees": total_entrees,
            "total_sorties": total_sorties,
            "net": total_entrees - total_sorties,
            "solde": _get_caisse_solde(),
        })


# ===========================================================================
# Banque
# ===========================================================================
class BanqueViewSet(viewsets.ModelViewSet):
    queryset = Banque.objects.all()
    serializer_class = BanqueSerializer

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def retrait(self, request, pk=None):
        """Withdraw money from bank to caisse."""
        banque = self.get_object()
        montant = Decimal(str(request.data.get("montant", 0)))
        note = request.data.get("note", "")

        if montant <= 0:
            return Response({"detail": "Montant invalide."}, status=400)

        _create_banque_tx(
            banque,
            f"Retrait vers caisse" + (f" - {note}" if note else ""),
            sortie=montant,
        )
        _create_caisse_tx(
            f"Retrait banque: {banque.nom}" + (f" - {note}" if note else ""),
            entree=montant,
            related_type="retrait_banque",
            related_id=banque.pk,
        )

        return Response({"solde_banque": banque.solde, "solde_caisse": _get_caisse_solde()})

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def transfert(self, request, pk=None):
        """Transfer money between two bank accounts."""
        de_banque = self.get_object()
        vers_banque_id = request.data.get("vers_banque")
        montant = Decimal(str(request.data.get("montant", 0)))
        note = request.data.get("note", "")

        if montant <= 0:
            return Response({"detail": "Montant invalide."}, status=400)

        try:
            vers_banque = Banque.objects.get(pk=vers_banque_id)
        except Banque.DoesNotExist:
            return Response({"detail": "Banque destination introuvable."}, status=400)

        if de_banque.pk == vers_banque.pk:
            return Response(
                {"detail": "La banque source et destination doivent être différentes."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        _create_banque_tx(de_banque, f"Transfert vers {vers_banque.nom}" + (f" - {note}" if note else ""), sortie=montant)
        _create_banque_tx(vers_banque, f"Transfert depuis {de_banque.nom}" + (f" - {note}" if note else ""), entree=montant)

        TransfertBancaire.objects.create(
            de_banque=de_banque, vers_banque=vers_banque,
            montant=montant, note=note,
        )

        return Response({
            "de_banque": BanqueSerializer(de_banque).data,
            "vers_banque": BanqueSerializer(vers_banque).data,
        })

    @action(detail=True, methods=["get"])
    def releve(self, request, pk=None):
        """Bank statement (transactions)."""
        banque = self.get_object()
        qs = BanqueTransaction.objects.filter(banque=banque)
        start, end = _parse_date_range(request)
        if start:
            qs = qs.filter(date__gte=start)
        if end:
            qs = qs.filter(date__lte=end)
        return Response({
            "banque": BanqueSerializer(banque).data,
            "transactions": BanqueTransactionSerializer(qs, many=True).data,
        })

    @action(detail=True, methods=["get"])
    def statement(self, request, pk=None):
        """Alias for releve for english convenience."""
        return self.releve(request, pk)


# ===========================================================================
# Depense
# ===========================================================================
class DepenseViewSet(viewsets.ModelViewSet):
    queryset = Depense.objects.select_related("banque")
    serializer_class = DepenseSerializer
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        qs = super().get_queryset()
        start, end = _parse_date_range(self.request)
        if start:
            qs = qs.filter(date__gte=start)
        if end:
            qs = qs.filter(date__lte=end)
        return qs

    @transaction.atomic
    def perform_create(self, serializer):
        # Validate before saving to avoid orphan records on rollback
        mode = serializer.validated_data.get("mode_paiement", "especes")
        banque = serializer.validated_data.get("banque")
        if mode == "banque" and not banque:
            raise drf_serializers.ValidationError({"detail": "Veuillez choisir une banque."})
        depense = serializer.save()
        desc = f"Depense: {depense.type}" + (f" - {depense.note}" if depense.note else "")
        if depense.mode_paiement == "especes":
            _create_caisse_tx(desc, sortie=depense.montant, related_type="depense", related_id=depense.pk)
        elif depense.mode_paiement == "banque" and depense.banque:
            _create_banque_tx(depense.banque, desc, sortie=depense.montant)

    @transaction.atomic
    def perform_destroy(self, instance):
        desc = f"Annulation depense: {instance.type}" + (f" - {instance.note}" if instance.note else "")
        if instance.mode_paiement == "especes":
            _create_caisse_tx(desc, entree=instance.montant, related_type="annulation_depense", related_id=instance.pk)
        elif instance.mode_paiement == "banque" and instance.banque:
            _create_banque_tx(instance.banque, desc, entree=instance.montant)
        instance.delete()


# ===========================================================================
# Revenue
# ===========================================================================
class RevenueViewSet(viewsets.ModelViewSet):
    queryset = Revenue.objects.select_related("banque")
    serializer_class = RevenueSerializer
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        qs = super().get_queryset()
        start, end = _parse_date_range(self.request)
        if start:
            qs = qs.filter(date__gte=start)
        if end:
            qs = qs.filter(date__lte=end)
        return qs

    @transaction.atomic
    def perform_create(self, serializer):
        mode = serializer.validated_data.get("mode_paiement", "especes")
        banque = serializer.validated_data.get("banque")
        if mode == "banque" and not banque:
            raise drf_serializers.ValidationError({"detail": "Veuillez choisir une banque."})
        revenu = serializer.save()
        desc = f"Revenu: {revenu.nom}" + (f" - {revenu.note}" if revenu.note else "")
        if revenu.mode_paiement == "especes":
            _create_caisse_tx(desc, entree=revenu.montant, related_type="revenu", related_id=revenu.pk)
        elif revenu.mode_paiement == "banque" and revenu.banque:
            _create_banque_tx(revenu.banque, desc, entree=revenu.montant)

    @transaction.atomic
    def perform_destroy(self, instance):
        desc = f"Annulation revenu: {instance.nom}" + (f" - {instance.note}" if instance.note else "")
        if instance.mode_paiement == "especes":
            _create_caisse_tx(desc, sortie=instance.montant, related_type="annulation_revenu", related_id=instance.pk)
        elif instance.mode_paiement == "banque" and instance.banque:
            _create_banque_tx(instance.banque, desc, sortie=instance.montant)
        instance.delete()


# ===========================================================================
# Salaires (Employees + payments)
# ===========================================================================
class EmployeViewSet(viewsets.ModelViewSet):
    queryset = Employe.objects.prefetch_related("paiements")
    serializer_class = EmployeSerializer

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def pay_salary(self, request, pk=None):
        employe = self.get_object()
        montant = Decimal(str(request.data.get("montant", employe.salaire_fixe)))
        mode = request.data.get("mode_paiement", "especes")
        banque_id = request.data.get("banque")
        note = request.data.get("note", "")

        if montant <= 0:
            return Response({"detail": "Montant invalide."}, status=400)
        if mode == "banque" and not banque_id:
            return Response({"detail": "Veuillez choisir une banque."}, status=400)

        banque = None
        if mode == "banque" and banque_id:
            try:
                banque = Banque.objects.get(pk=banque_id)
            except Banque.DoesNotExist:
                return Response({"detail": "Banque introuvable."}, status=400)

        payment = SalairePayment.objects.create(
            employe=employe,
            montant=montant,
            mode_paiement=mode,
            banque=banque,
            note=note,
        )

        desc = f"Salaire: {employe.nom}" + (f" - {note}" if note else "")
        if mode == "especes":
            _create_caisse_tx(desc, sortie=montant, related_type="salaire", related_id=payment.pk)
        elif mode == "banque" and banque:
            _create_banque_tx(banque, desc, sortie=montant)

        employe.refresh_from_db()
        return Response(EmployeSerializer(employe).data)

    @action(detail=True, methods=["get"])
    def fiche(self, request, pk=None):
        """Employee file: basic info + all salary payments."""
        employe = self.get_object()
        payments = SalairePayment.objects.filter(employe=employe)
        start, end = _parse_date_range(request)
        if start:
            payments = payments.filter(date__gte=start)
        if end:
            payments = payments.filter(date__lte=end)
        total = payments.aggregate(total=Sum("montant"))["total"] or 0
        return Response({
            "employe": EmployeSerializer(employe).data,
            "paiements": SalairePaymentSerializer(payments, many=True).data,
            "total_paye": total,
        })


# ===========================================================================
# Rapports (Reports)
# ===========================================================================
class RapportViewSet(viewsets.ViewSet):

    @action(detail=False, methods=["get"])
    def summary(self, request):
        start, end = _parse_date_range(request)

        filters = {}
        if start:
            filters["date__gte"] = start
        if end:
            filters["date__lte"] = end

        # Total ventes
        ventes_qs = Vente.objects.filter(**filters)
        total_ventes = ventes_qs.aggregate(t=Sum("montant_total"))["t"] or Decimal("0")
        total_paye_ventes = ventes_qs.aggregate(t=Sum("montant_paye"))["t"] or Decimal("0")

        # Cost of goods sold (sum of prix_achat * quantite for sold items)
        vente_items_qs = VenteItem.objects.filter(
            vente__in=ventes_qs
        ).select_related("produit")
        cout_achat = Decimal("0")
        for vi in vente_items_qs:
            if vi.produit:
                cout_achat += vi.produit.prix_achat * vi.quantite

        # Profit
        benefice_brut = total_ventes - cout_achat

        # Depenses
        depenses_qs = Depense.objects.filter(**filters)
        total_depenses = depenses_qs.aggregate(t=Sum("montant"))["t"] or Decimal("0")

        # Revenus (other income)
        revenus_qs = Revenue.objects.filter(**filters)
        total_revenus = revenus_qs.aggregate(t=Sum("montant"))["t"] or Decimal("0")

        # Salaires
        salaires_qs = SalairePayment.objects.filter(**filters)
        total_salaires = salaires_qs.aggregate(t=Sum("montant"))["t"] or Decimal("0")

        total_entrees = total_paye_ventes + total_revenus
        total_sorties = total_depenses + total_salaires
        net = total_entrees - total_sorties

        # Top products by quantity sold
        top_products = (
            VenteItem.objects.filter(vente__in=ventes_qs)
            .values("produit__nom")
            .annotate(
                total_qty=Sum("quantite"),
                total_revenue=Sum("total"),
            )
            .order_by("-total_revenue")[:5]
        )

        # Payment mode distribution
        especes_total = ventes_qs.filter(mode_paiement="especes").aggregate(t=Sum("montant_paye"))["t"] or 0
        banque_total = ventes_qs.filter(mode_paiement="banque").aggregate(t=Sum("montant_paye"))["t"] or 0

        # Depenses by type
        depenses_par_type = (
            depenses_qs.values("type")
            .annotate(total=Sum("montant"))
            .order_by("-total")
        )

        return Response({
            "total_ventes": total_ventes,
            "total_paye_ventes": total_paye_ventes,
            "cout_achat": cout_achat,
            "benefice_brut": benefice_brut,
            "total_depenses": total_depenses,
            "total_revenus": total_revenus,
            "total_salaires": total_salaires,
            "total_entrees": total_entrees,
            "total_sorties": total_sorties,
            "net": net,
            "solde_caisse": _get_caisse_solde(),
            "top_products": list(top_products),
            "paiement_especes": especes_total,
            "paiement_banque": banque_total,
            "depenses_par_type": list(depenses_par_type),
        })
