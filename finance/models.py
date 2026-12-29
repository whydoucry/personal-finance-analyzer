from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Account(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="finance_accounts",
    )
    name = models.CharField(max_length=100)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(
                fields=("owner", "name"),
                name="unique_account_name_per_owner",
            )
        ]

    def __str__(self):
        return self.name


class Category(models.Model):
    class Kind(models.TextChoices):
        EXPENSE = "expense", "Расход"
        INCOME = "income", "Доход"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="finance_categories",
    )
    name = models.CharField(max_length=100)
    kind = models.CharField(max_length=10, choices=Kind.choices)

    class Meta:
        ordering = ("kind", "name")
        constraints = [
            models.UniqueConstraint(
                fields=("owner", "name", "kind"),
                name="unique_category_name_kind_per_owner",
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.get_kind_display().lower()})"


class Transaction(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="finance_transactions",
    )
    account = models.ForeignKey(
        Account,
        on_delete=models.PROTECT,
        related_name="transactions",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="transactions",
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    date = models.DateField()
    description = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-date", "-id")
        indexes = [
            models.Index(fields=("owner", "date"), name="txn_owner_date_idx"),
            models.Index(fields=("owner", "category"), name="txn_owner_category_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="transaction_amount_positive",
            )
        ]

    def __str__(self):
        return f"{self.date}: {self.amount} — {self.category.name}"


class Budget(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="finance_budgets",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.CASCADE,
        related_name="budgets",
    )
    year = models.PositiveSmallIntegerField()
    month = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(12)]
    )
    limit_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )

    class Meta:
        ordering = ("-year", "-month", "category__name")
        constraints = [
            models.UniqueConstraint(
                fields=("owner", "category", "year", "month"),
                name="unique_budget_per_owner_category_month",
            ),
            models.CheckConstraint(
                condition=models.Q(month__gte=1, month__lte=12),
                name="budget_month_between_1_and_12",
            ),
            models.CheckConstraint(
                condition=models.Q(limit_amount__gt=0),
                name="budget_limit_positive",
            ),
        ]

    def __str__(self):
        return f"{self.category.name}: {self.month:02d}/{self.year}"
