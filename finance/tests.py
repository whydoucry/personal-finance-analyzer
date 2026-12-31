from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from .forms import BudgetForm, CategoryForm, TransactionForm
from .models import Account, Budget, Category, Transaction
from .services import BudgetAnalyzer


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

    def test_budget_form_validates_duplicate_period_before_save(self):
        Budget.objects.create(
            owner=self.user,
            category=self.category,
            year=2026,
            month=12,
            limit_amount=Decimal("1000.00"),
        )
        form = BudgetForm(
            data={
                "category": self.category.pk,
                "year": 2026,
                "month": 12,
                "limit_amount": "1500.00",
            },
            user=self.user,
        )

        self.assertFalse(form.is_valid())
        self.assertIn("__all__", form.errors)

    def test_category_form_validates_duplicate_name_for_current_user(self):
        form = CategoryForm(
            data={"name": "Продукты", "kind": Category.Kind.EXPENSE},
            user=self.user,
        )

        self.assertFalse(form.is_valid())


class BudgetAnalyzerTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(username="alice", password="safe-pass")
        self.other_user = user_model.objects.create_user(
            username="bob",
            password="safe-pass",
        )
        self.account = Account.objects.create(owner=self.user, name="Основной")
        self.food = Category.objects.create(
            owner=self.user,
            name="Продукты",
            kind=Category.Kind.EXPENSE,
        )
        self.transport = Category.objects.create(
            owner=self.user,
            name="Транспорт",
            kind=Category.Kind.EXPENSE,
        )
        self.salary = Category.objects.create(
            owner=self.user,
            name="Зарплата",
            kind=Category.Kind.INCOME,
        )

    def add_transaction(self, category, amount, date, owner=None, account=None):
        return Transaction.objects.create(
            owner=owner or self.user,
            account=account or self.account,
            category=category,
            amount=Decimal(amount),
            date=date,
        )

    def test_analyze_sums_month_categories_and_budgets_for_current_user(self):
        self.add_transaction(self.salary, "100000.00", "2026-12-01")
        self.add_transaction(self.food, "3000.00", "2026-12-02")
        self.add_transaction(self.transport, "2000.00", "2026-12-03")
        other_account = Account.objects.create(owner=self.other_user, name="Чужой")
        other_category = Category.objects.create(
            owner=self.other_user,
            name="Чужие расходы",
            kind=Category.Kind.EXPENSE,
        )
        self.add_transaction(
            other_category,
            "999999.00",
            "2026-12-04",
            owner=self.other_user,
            account=other_account,
        )
        Budget.objects.create(
            owner=self.user,
            category=self.food,
            year=2026,
            month=12,
            limit_amount=Decimal("2500.00"),
        )
        Budget.objects.create(
            owner=self.user,
            category=self.transport,
            year=2026,
            month=12,
            limit_amount=Decimal("3000.00"),
        )

        result = BudgetAnalyzer(self.user).analyze(2026, 12)
        spending = {category.name: category for category in result.categories}

        self.assertEqual(result.income_total, Decimal("100000.00"))
        self.assertEqual(result.expense_total, Decimal("5000.00"))
        self.assertEqual(result.balance, Decimal("95000.00"))
        self.assertEqual(spending["Продукты"].remaining, Decimal("-500.00"))
        self.assertTrue(spending["Продукты"].is_over_budget)
        self.assertEqual(spending["Продукты"].over_by, Decimal("500.00"))
        self.assertEqual(spending["Транспорт"].remaining, Decimal("1000.00"))
        self.assertFalse(spending["Транспорт"].is_over_budget)

    def test_forecast_averages_last_three_expense_months_and_rolls_year(self):
        self.add_transaction(self.food, "1000.00", "2026-09-03")
        self.add_transaction(self.food, "100.00", "2026-10-03")
        self.add_transaction(self.transport, "30.00", "2026-10-04")
        self.add_transaction(self.food, "200.00", "2026-11-03")
        self.add_transaction(self.food, "300.00", "2026-12-03")
        self.add_transaction(self.transport, "90.00", "2026-12-04")
        self.add_transaction(self.food, "500.00", "2027-01-03")

        forecast = BudgetAnalyzer(self.user).analyze(2026, 12).forecast
        categories = {category.name: category for category in forecast.categories}

        self.assertTrue(forecast.available)
        self.assertEqual((forecast.target_year, forecast.target_month), (2027, 1))
        self.assertEqual(forecast.source_months, ("2026-10", "2026-11", "2026-12"))
        self.assertEqual(forecast.monthly_total, Decimal("240.00"))
        self.assertEqual(categories["Продукты"].monthly_average, Decimal("200.00"))
        self.assertEqual(categories["Транспорт"].monthly_average, Decimal("60.00"))
        self.assertEqual(categories["Транспорт"].observed_months, 2)

    def test_forecast_does_not_fill_months_without_expenses_with_zero(self):
        self.add_transaction(self.food, "120.00", "2026-10-03")
        self.add_transaction(self.food, "180.00", "2026-12-03")

        forecast = BudgetAnalyzer(self.user).analyze(2026, 12).forecast

        self.assertFalse(forecast.available)
        self.assertIsNone(forecast.monthly_total)
        self.assertEqual(forecast.source_months, ("2026-10", "2026-12"))
        self.assertEqual(forecast.categories, ())

    def test_empty_history_returns_zero_totals_and_unavailable_forecast(self):
        result = BudgetAnalyzer(self.user).analyze(2026, 12)

        self.assertEqual(result.income_total, Decimal("0.00"))
        self.assertEqual(result.expense_total, Decimal("0.00"))
        self.assertEqual(result.balance, Decimal("0.00"))
        self.assertFalse(result.forecast.available)
        self.assertEqual(result.forecast.source_months, ())


class FinancePageTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(username="alice", password="safe-pass")
        self.account = Account.objects.create(owner=self.user, name="Основной")
        self.category = Category.objects.create(
            owner=self.user,
            name="Продукты",
            kind=Category.Kind.EXPENSE,
        )

    def test_dashboard_requires_login(self):
        response = self.client.get(reverse("dashboard"))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('dashboard')}",
        )

    def test_registration_logs_in_new_user(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "new-user",
                "email": "new@example.com",
                "password1": "AQuiteLong-Generated-Passphrase-981!",
                "password2": "AQuiteLong-Generated-Passphrase-981!",
            },
        )

        self.assertRedirects(response, reverse("dashboard"))
        self.assertTrue(
            get_user_model().objects.filter(username="new-user").exists()
        )
        self.assertEqual(
            int(self.client.session["_auth_user_id"]),
            get_user_model().objects.get(username="new-user").pk,
        )

    def test_dashboard_shows_clear_empty_state_and_setup_links(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Привет, alice!")
        self.assertContains(response, "Доходы")
        self.assertContains(response, "Расходы")
        self.assertContains(response, "недостаточно истории для прогноза")
        self.assertContains(response, reverse("transaction-create"))

    def test_transaction_page_saves_operation_for_signed_in_user(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("transaction-create"),
            {
                "account": self.account.pk,
                "category": self.category.pk,
                "amount": "450.00",
                "date": "2026-12-30",
                "description": "Покупки",
            },
        )

        self.assertRedirects(response, reverse("dashboard"))
        transaction = Transaction.objects.get(description="Покупки")
        self.assertEqual(transaction.owner, self.user)

    def test_dashboard_renders_budget_status_and_forecast(self):
        Budget.objects.create(
            owner=self.user,
            category=self.category,
            year=2026,
            month=12,
            limit_amount=Decimal("300.00"),
        )
        for month, amount in ((10, "100.00"), (11, "200.00"), (12, "450.00")):
            Transaction.objects.create(
                owner=self.user,
                account=self.account,
                category=self.category,
                amount=Decimal(amount),
                date=f"2026-{month:02d}-10",
            )
        self.client.force_login(self.user)

        response = self.client.get(
            reverse("dashboard"),
            {"year": "2026", "month": "12"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Превышение")
        self.assertContains(response, "Продукты")
        self.assertContains(response, "250")
