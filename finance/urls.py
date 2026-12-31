from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("register/", views.register, name="register"),
    path("accounts/new/", views.account_create, name="account-create"),
    path("categories/new/", views.category_create, name="category-create"),
    path("transactions/new/", views.transaction_create, name="transaction-create"),
    path("budgets/new/", views.budget_create, name="budget-create"),
]
