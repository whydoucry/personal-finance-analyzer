from django.contrib import admin

from .models import Account, Budget, Category, Transaction


@admin.register(Account)
class AccountAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "owner__username")


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "kind")
    list_filter = ("kind",)
    search_fields = ("name", "owner__username")


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ("date", "owner", "category", "account", "amount")
    list_filter = ("date", "category__kind")
    search_fields = ("description", "owner__username", "category__name")
    date_hierarchy = "date"


@admin.register(Budget)
class BudgetAdmin(admin.ModelAdmin):
    list_display = ("owner", "category", "year", "month", "limit_amount")
    list_filter = ("year", "month")
    search_fields = ("owner__username", "category__name")
