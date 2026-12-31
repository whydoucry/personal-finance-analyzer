from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

import pandas as pd
from django.contrib.auth.models import AbstractBaseUser
from django.db.models import Q, Sum

from .models import Budget, Category, Transaction

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
REQUIRED_MONTHS = 3


@dataclass(frozen=True)
class CategorySpending:
    category_id: int
    name: str
    actual: Decimal
    limit: Decimal | None
    remaining: Decimal | None

    @property
    def is_over_budget(self) -> bool:
        return self.remaining is not None and self.remaining < ZERO

    @property
    def over_by(self) -> Decimal:
        return -self.remaining if self.is_over_budget else ZERO


@dataclass(frozen=True)
class CategoryForecast:
    category_id: int
    name: str
    monthly_average: Decimal
    observed_months: int


@dataclass(frozen=True)
class ExpenseForecast:
    target_year: int
    target_month: int
    available: bool
    monthly_total: Decimal | None
    source_months: tuple[str, ...]
    categories: tuple[CategoryForecast, ...]


@dataclass(frozen=True)
class BudgetAnalysis:
    year: int
    month: int
    income_total: Decimal
    expense_total: Decimal
    balance: Decimal
    categories: tuple[CategorySpending, ...]
    forecast: ExpenseForecast


def _mean_decimal(values: pd.Series) -> Decimal:
    average = sum(values, ZERO) / Decimal(len(values))
    return average.quantize(CENT, rounding=ROUND_HALF_UP)


class BudgetAnalyzer:
    def __init__(self, user: AbstractBaseUser):
        self.user = user

    def analyze(self, year: int, month: int) -> BudgetAnalysis:
        report_start = date(year, month, 1)
        if month == 12:
            next_month_start = date(year + 1, 1, 1)
        else:
            next_month_start = date(year, month + 1, 1)

        report_transactions = Transaction.objects.filter(
            owner=self.user,
            account__owner=self.user,
            category__owner=self.user,
            date__gte=report_start,
            date__lt=next_month_start,
        )
        totals = report_transactions.aggregate(
            income=Sum(
                "amount",
                filter=Q(category__kind=Category.Kind.INCOME),
            ),
            expenses=Sum(
                "amount",
                filter=Q(category__kind=Category.Kind.EXPENSE),
            ),
        )
        income_total = totals["income"] or ZERO
        expense_total = totals["expenses"] or ZERO

        category_totals = report_transactions.filter(
            category__kind=Category.Kind.EXPENSE,
        ).values(
            "category_id",
            "category__name",
        ).annotate(
            actual=Sum("amount"),
        ).order_by("category__name")
        spending_by_category = {
            row["category_id"]: {
                "name": row["category__name"],
                "actual": row["actual"],
            }
            for row in category_totals
        }

        budgets = Budget.objects.filter(
            owner=self.user,
            category__owner=self.user,
            category__kind=Category.Kind.EXPENSE,
            year=year,
            month=month,
        ).values(
            "category_id",
            "category__name",
            "limit_amount",
        )
        limits_by_category = {
            row["category_id"]: {
                "name": row["category__name"],
                "limit": row["limit_amount"],
            }
            for row in budgets
        }

        categories = []
        for category_id in spending_by_category.keys() | limits_by_category.keys():
            spending = spending_by_category.get(category_id)
            budget = limits_by_category.get(category_id)
            actual = spending["actual"] if spending else ZERO
            limit = budget["limit"] if budget else None
            name = spending["name"] if spending else budget["name"]
            categories.append(
                CategorySpending(
                    category_id=category_id,
                    name=name,
                    actual=actual,
                    limit=limit,
                    remaining=(limit - actual) if limit is not None else None,
                )
            )
        categories.sort(key=lambda category: category.name.casefold())

        return BudgetAnalysis(
            year=year,
            month=month,
            income_total=income_total,
            expense_total=expense_total,
            balance=income_total - expense_total,
            categories=tuple(categories),
            forecast=self._forecast(year, month, next_month_start),
        )

    def _forecast(
        self,
        year: int,
        month: int,
        next_month_start: date,
    ) -> ExpenseForecast:
        target_year, target_month = (year + 1, 1) if month == 12 else (year, month + 1)
        monthly_categories = list(
            Transaction.objects.filter(
                owner=self.user,
                account__owner=self.user,
                category__owner=self.user,
                category__kind=Category.Kind.EXPENSE,
                date__lt=next_month_start,
            ).values(
                "date__year",
                "date__month",
                "category_id",
                "category__name",
            ).annotate(
                amount=Sum("amount"),
            ).order_by(
                "date__year",
                "date__month",
                "category__name",
            )
        )
        if not monthly_categories:
            return ExpenseForecast(
                target_year=target_year,
                target_month=target_month,
                available=False,
                monthly_total=None,
                source_months=(),
                categories=(),
            )

        frame = pd.DataFrame(monthly_categories).rename(
            columns={
                "date__year": "year",
                "date__month": "month",
                "category__name": "category_name",
            }
        )
        frame["period"] = [
            pd.Period(year=int(row.year), month=int(row.month), freq="M")
            for row in frame.itertuples()
        ]
        source_periods = tuple(
            frame.groupby("period", sort=True)["amount"].sum().index[-REQUIRED_MONTHS:]
        )
        source_months = tuple(str(period) for period in source_periods)

        if len(source_periods) < REQUIRED_MONTHS:
            return ExpenseForecast(
                target_year=target_year,
                target_month=target_month,
                available=False,
                monthly_total=None,
                source_months=source_months,
                categories=(),
            )

        recent = frame[frame["period"].isin(source_periods)]
        monthly_totals = recent.groupby("period", sort=True)["amount"].sum()
        monthly_average = _mean_decimal(monthly_totals)
        category_averages = (
            recent.groupby(
                ["category_id", "category_name"],
                as_index=False,
                sort=True,
            )
            .agg(
                monthly_average=("amount", _mean_decimal),
                observed_months=("amount", "size"),
            )
            .sort_values("category_name", key=lambda names: names.str.casefold())
        )
        category_forecasts = tuple(
            CategoryForecast(
                category_id=int(row.category_id),
                name=row.category_name,
                monthly_average=row.monthly_average,
                observed_months=int(row.observed_months),
            )
            for row in category_averages.itertuples()
        )
        return ExpenseForecast(
            target_year=target_year,
            target_month=target_month,
            available=True,
            monthly_total=monthly_average,
            source_months=source_months,
            categories=category_forecasts,
        )
