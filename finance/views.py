from datetime import date

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone

from .forms import (
    AccountForm,
    BudgetForm,
    CategoryForm,
    ReportPeriodForm,
    SignUpForm,
    TransactionForm,
)
from .models import Account, Category, Transaction
from .services import BudgetAnalyzer


@login_required
def dashboard(request):
    today = timezone.localdate()
    period_form = ReportPeriodForm(
        request.GET or None,
        initial={"year": today.year, "month": today.month},
    )
    if request.GET and period_form.is_valid():
        year = period_form.cleaned_data["year"]
        month = int(period_form.cleaned_data["month"])
    else:
        year, month = today.year, today.month

    analysis = BudgetAnalyzer(request.user).analyze(year, month)
    return render(
        request,
        "finance/dashboard.html",
        {
            "analysis": analysis,
            "period_form": period_form,
            "report_date": date(year, month, 1),
            "accounts_count": Account.objects.filter(owner=request.user).count(),
            "categories_count": Category.objects.filter(owner=request.user).count(),
            "recent_transactions": (
                Transaction.objects.filter(owner=request.user)
                .select_related("account", "category")
                .order_by("-date", "-id")[:8]
            ),
        },
    )


def _create_record(request, form_class, title, description):
    form = form_class(
        request.POST if request.method == "POST" else None,
        user=request.user,
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, description)
        return redirect("dashboard")
    return render(
        request,
        "finance/form.html",
        {"form": form, "title": title},
    )


@login_required
def account_create(request):
    return _create_record(
        request,
        AccountForm,
        "Новый счёт",
        "Счёт добавлен.",
    )


@login_required
def category_create(request):
    return _create_record(
        request,
        CategoryForm,
        "Новая категория",
        "Категория добавлена.",
    )


@login_required
def transaction_create(request):
    return _create_record(
        request,
        TransactionForm,
        "Новая операция",
        "Операция добавлена.",
    )


@login_required
def budget_create(request):
    return _create_record(
        request,
        BudgetForm,
        "Лимит расходов",
        "Лимит сохранён.",
    )


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect("dashboard")
    return render(request, "registration/signup.html", {"form": form})
