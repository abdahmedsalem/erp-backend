from django.db import models
from django.utils import timezone


# ---------------------------------------------------------------------------
# Societe (company info - singleton)
# ---------------------------------------------------------------------------
class Societe(models.Model):
    nom = models.CharField(max_length=255, default="Teyssir ERP")
    telephone = models.CharField(max_length=50, blank=True, default="")
    adresse = models.TextField(blank=True, default="")
    email = models.EmailField(blank=True, default="")
    site_web = models.URLField(blank=True, default="")
    logo = models.ImageField(upload_to="societe/", blank=True, null=True)

    class Meta:
        verbose_name = "Societe"
        verbose_name_plural = "Societe"

    def __str__(self):
        return self.nom


# ---------------------------------------------------------------------------
# User (PIN-based, with per-module permissions)
# ---------------------------------------------------------------------------
class User(models.Model):
    username = models.CharField(max_length=100, unique=True)
    pin = models.CharField(max_length=20)
    # Per-module permission flags
    perm_stock = models.BooleanField(default=False)
    perm_clients = models.BooleanField(default=False)
    perm_fournisseurs = models.BooleanField(default=False)
    perm_vente = models.BooleanField(default=False)
    perm_factures = models.BooleanField(default=False)
    perm_caisse = models.BooleanField(default=False)
    perm_banques = models.BooleanField(default=False)
    perm_depenses = models.BooleanField(default=False)
    perm_revenus = models.BooleanField(default=False)
    perm_salaires = models.BooleanField(default=False)
    perm_rapports = models.BooleanField(default=False)
    perm_users = models.BooleanField(default=False)
    perm_societe = models.BooleanField(default=False)
    is_admin = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Utilisateur"
        verbose_name_plural = "Utilisateurs"

    def __str__(self):
        return self.username


# ---------------------------------------------------------------------------
# Produit (Stock)
# ---------------------------------------------------------------------------
class Produit(models.Model):
    nom = models.CharField(max_length=255)
    prix_achat = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    prix_vente = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    quantite = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    date_expiration = models.DateField(blank=True, null=True)
    is_initial = models.BooleanField(default=False, help_text="Stock initial (ancien stock)")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Produit"
        verbose_name_plural = "Produits"

    def __str__(self):
        return self.nom


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------
class Client(models.Model):
    nom = models.CharField(max_length=255)
    telephone = models.CharField(max_length=50, blank=True, default="")
    solde = models.DecimalField(
        max_digits=12, decimal_places=2, default=0,
        help_text="Solde de dette du client (positif = le client doit)"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nom"]
        verbose_name = "Client"
        verbose_name_plural = "Clients"

    def __str__(self):
        return self.nom


# ---------------------------------------------------------------------------
# Fournisseur
# ---------------------------------------------------------------------------
class Fournisseur(models.Model):
    nom = models.CharField(max_length=255)
    telephone = models.CharField(max_length=50, blank=True, default="")
    dettes = models.DecimalField(
        max_digits=12, decimal_places=2, default=0,
        help_text="Dettes envers le fournisseur"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nom"]
        verbose_name = "Fournisseur"
        verbose_name_plural = "Fournisseurs"

    def __str__(self):
        return self.nom


# ---------------------------------------------------------------------------
# Banque
# ---------------------------------------------------------------------------
class Banque(models.Model):
    nom = models.CharField(max_length=255)
    solde = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nom"]
        verbose_name = "Banque"
        verbose_name_plural = "Banques"

    def __str__(self):
        return self.nom


# ---------------------------------------------------------------------------
# Vente
# ---------------------------------------------------------------------------
class Vente(models.Model):
    MODE_CHOICES = [
        ("especes", "Especes"),
        ("banque", "Banque"),
    ]

    client = models.ForeignKey(
        Client, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="ventes"
    )
    date = models.DateTimeField(default=timezone.now)
    montant_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    montant_paye = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    reste = models.DecimalField(
        max_digits=12, decimal_places=2, default=0,
        help_text="Montant restant (dette)"
    )
    mode_paiement = models.CharField(max_length=20, choices=MODE_CHOICES, default="especes")
    banque = models.ForeignKey(
        Banque, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="ventes"
    )

    class Meta:
        ordering = ["-date"]
        verbose_name = "Vente"
        verbose_name_plural = "Ventes"

    def __str__(self):
        return f"Vente #{self.pk} - {self.montant_total} MRU"


# ---------------------------------------------------------------------------
# VenteItem
# ---------------------------------------------------------------------------
class VenteItem(models.Model):
    vente = models.ForeignKey(Vente, on_delete=models.CASCADE, related_name="items")
    produit = models.ForeignKey(
        Produit, on_delete=models.SET_NULL, null=True, related_name="vente_items"
    )
    quantite = models.DecimalField(max_digits=12, decimal_places=2, default=1)
    prix_unitaire = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        verbose_name = "Article de vente"
        verbose_name_plural = "Articles de vente"

    def __str__(self):
        return f"{self.produit} x {self.quantite}"


# ---------------------------------------------------------------------------
# Facture (Invoice)
# ---------------------------------------------------------------------------
class Facture(models.Model):
    numero = models.CharField(max_length=20, unique=True, editable=False)
    date = models.DateTimeField(default=timezone.now)
    client = models.ForeignKey(
        Client, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="factures"
    )
    vente = models.OneToOneField(
        Vente, on_delete=models.CASCADE, related_name="facture"
    )
    montant = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    paye = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        ordering = ["-date"]
        verbose_name = "Facture"
        verbose_name_plural = "Factures"

    def __str__(self):
        return self.numero

    def save(self, *args, **kwargs):
        if not self.numero:
            self.numero = self._generate_numero()
        super().save(*args, **kwargs)

    @staticmethod
    def _generate_numero():
        now = timezone.now()
        prefix = now.strftime("INV-%y%m")
        last = (
            Facture.objects.filter(numero__startswith=prefix)
            .order_by("-numero")
            .first()
        )
        if last:
            seq = int(last.numero[-3:]) + 1
        else:
            seq = 1
        return f"{prefix}{seq:03d}"


# ---------------------------------------------------------------------------
# CaisseTransaction
# ---------------------------------------------------------------------------
class CaisseTransaction(models.Model):
    date = models.DateTimeField(default=timezone.now)
    description = models.CharField(max_length=500, blank=True, default="")
    entree = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    sortie = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    solde_apres = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    # Generic relation info (e.g. "vente", "depense", "revenu", etc.)
    related_type = models.CharField(max_length=50, blank=True, default="")
    related_id = models.PositiveIntegerField(blank=True, null=True)

    class Meta:
        ordering = ["-date", "-pk"]
        verbose_name = "Transaction Caisse"
        verbose_name_plural = "Transactions Caisse"

    def __str__(self):
        return f"{self.date:%Y-%m-%d} | +{self.entree} -{self.sortie}"


# ---------------------------------------------------------------------------
# BanqueTransaction
# ---------------------------------------------------------------------------
class BanqueTransaction(models.Model):
    banque = models.ForeignKey(
        Banque, on_delete=models.CASCADE, related_name="transactions"
    )
    date = models.DateTimeField(default=timezone.now)
    description = models.CharField(max_length=500, blank=True, default="")
    entree = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    sortie = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    solde_apres = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    related_type = models.CharField(max_length=50, blank=True, default="")
    related_id = models.PositiveIntegerField(blank=True, null=True)

    class Meta:
        ordering = ["-date", "-pk"]
        verbose_name = "Transaction Banque"
        verbose_name_plural = "Transactions Banque"

    def __str__(self):
        return f"{self.banque.nom} {self.date:%Y-%m-%d} | +{self.entree} -{self.sortie}"


# ---------------------------------------------------------------------------
# Depense
# ---------------------------------------------------------------------------
class Depense(models.Model):
    TYPE_CHOICES = [
        ("Eau", "Eau"),
        ("Electricite", "Electricite"),
        ("Taxe", "Taxe"),
        ("Loyer", "Loyer"),
        ("Frais Bancaires", "Frais Bancaires"),
        ("Frais de Retrait", "Frais de Retrait"),
        ("Autre", "Autre"),
    ]
    MODE_CHOICES = [
        ("especes", "Especes"),
        ("banque", "Banque"),
    ]

    type = models.CharField(max_length=50, choices=TYPE_CHOICES, default="Autre")
    montant = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    note = models.TextField(blank=True, default="")
    mode_paiement = models.CharField(max_length=20, choices=MODE_CHOICES, default="especes")
    banque = models.ForeignKey(
        Banque, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="depenses"
    )
    date = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-date"]
        verbose_name = "Depense"
        verbose_name_plural = "Depenses"

    def __str__(self):
        return f"{self.type} - {self.montant} MRU"


# ---------------------------------------------------------------------------
# Revenue
# ---------------------------------------------------------------------------
class Revenue(models.Model):
    MODE_CHOICES = [
        ("especes", "Especes"),
        ("banque", "Banque"),
    ]

    nom = models.CharField(max_length=255)
    note = models.TextField(blank=True, default="")
    montant = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    mode_paiement = models.CharField(max_length=20, choices=MODE_CHOICES, default="especes")
    banque = models.ForeignKey(
        Banque, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="revenus"
    )
    date = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-date"]
        verbose_name = "Revenu"
        verbose_name_plural = "Revenus"

    def __str__(self):
        return f"{self.nom} - {self.montant} MRU"


# ---------------------------------------------------------------------------
# Employe
# ---------------------------------------------------------------------------
class Employe(models.Model):
    nom = models.CharField(max_length=255)
    telephone = models.CharField(max_length=50, blank=True, default="")
    salaire_fixe = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nom"]
        verbose_name = "Employe"
        verbose_name_plural = "Employes"

    def __str__(self):
        return self.nom


# ---------------------------------------------------------------------------
# SalairePayment
# ---------------------------------------------------------------------------
class SalairePayment(models.Model):
    MODE_CHOICES = [
        ("especes", "Especes"),
        ("banque", "Banque"),
    ]

    employe = models.ForeignKey(
        Employe, on_delete=models.CASCADE, related_name="paiements"
    )
    montant = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    date = models.DateTimeField(default=timezone.now)
    mode_paiement = models.CharField(max_length=20, choices=MODE_CHOICES, default="especes")
    banque = models.ForeignKey(
        Banque, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="salaire_payments"
    )
    note = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-date"]
        verbose_name = "Paiement Salaire"
        verbose_name_plural = "Paiements Salaire"

    def __str__(self):
        return f"{self.employe.nom} - {self.montant} MRU"


# ---------------------------------------------------------------------------
# TransfertBancaire
# ---------------------------------------------------------------------------
class TransfertBancaire(models.Model):
    de_banque = models.ForeignKey(
        Banque, on_delete=models.CASCADE, related_name="transferts_sortants"
    )
    vers_banque = models.ForeignKey(
        Banque, on_delete=models.CASCADE, related_name="transferts_entrants"
    )
    montant = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    note = models.TextField(blank=True, default="")
    date = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-date"]
        verbose_name = "Transfert Bancaire"
        verbose_name_plural = "Transferts Bancaires"

    def __str__(self):
        return f"{self.de_banque.nom} -> {self.vers_banque.nom} : {self.montant} MRU"
