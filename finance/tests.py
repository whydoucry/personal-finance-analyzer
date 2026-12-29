from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from .forms import BudgetForm, TransactionForm
from .models import Account, Budget, Category, Transaction


class FinanceModelConstraintTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(username="alice", password="safe-pass")
        self.account = Account.objects.create(owner=self.user, name="Основной")
        self.category = Category.objects.create(
            owner=self.user,
            name="Продукты",
            kind=Category.Kind.EXPENSE,
        )

    def test_transaction_rejects_non_positive_amount(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Transaction.objects.create(
                    owner=self.user,
                    account=self.account,
                    category=self.category,
                    amount=Decimal("0"),
                    date="2026-12-01",
                )

    def test_category_name_is_unique_per_owner_and_kind(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Category.objects.create(
                    owner=self.user,
                    name="Продукты",
                    kind=Category.Kind.EXPENSE,
                )

    def test_budget_is_unique_per_category_and_month(self):
        Budget.objects.create(
            owner=self.user,
            category=self.category,
            year=2026,
            month=12,
            limit_amount=Decimal("10000.00"),
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Budget.objects.create(
                    owner=self.user,
                    category=self.category,
                    year=2026,
                    month=12,
                    limit_amount=Decimal("12000.00"),
                )


class FinanceFormTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(username="alice", password="safe-pass")
        self.other_user = user_model.objects.create_user(
            username="bob",
            password="safe-pass",
        )
        self.account = Account.objects.create(owner=self.user, name="Основной")
        self.category = Category.objects.create(
            owner=self.user,
            name="Продукты",
            kind=Category.Kind.EXPENSE,
        )
        self.other_account = Account.objects.create(
            owner=self.other_user,
            name="Чужой счёт",
        )
        self.other_category = Category.objects.create(
            owner=self.other_user,
            name="Чужая категория",
            kind=Category.Kind.EXPENSE,
        )

    def test_transaction_form_rejects_another_users_account_and_category(self):
        form = TransactionForm(
            data={
                "account": self.other_account.pk,
                "category": self.other_category.pk,
                "amount": "125.00",
                "date": "2026-12-01",
                "description": "",
            },
            user=self.user,
        )

        self.assertFalse(form.is_valid())
        self.assertIn("account", form.errors)
        self.assertIn("category", form.errors)

    def test_valid_transaction_form_sets_owner_from_authenticated_user(self):
        form = TransactionForm(
            data={
                "account": self.account.pk,
                "category": self.category.pk,
                "amount": "125.00",
                "date": "2026-12-01",
                "description": "Покупки",
            },
            user=self.user,
        )

        self.assertTrue(form.is_valid(), form.errors)
        transaction = form.save()
        self.assertEqual(transaction.owner, self.user)

    def test_budget_form_only_accepts_expense_categories_for_its_user(self):
        income_category = Category.objects.create(
            owner=self.user,
            name="Зарплата",
            kind=Category.Kind.INCOME,
        )
        form = BudgetForm(
            data={
                "category": income_category.pk,
                "year": 2026,
                "month": 12,
                "limit_amount": "5000.00",
            },
            user=self.user,
        )

        self.assertFalse(form.is_valid())
        self.assertIn("category", form.errors)
