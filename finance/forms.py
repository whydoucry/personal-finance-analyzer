from django import forms

from .models import Account, Budget, Category, Transaction


class OwnerModelForm(forms.ModelForm):
    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.owner = self.user
        if commit:
            instance.save()
            self.save_m2m()
        return instance


class AccountForm(OwnerModelForm):
    class Meta:
        model = Account
        fields = ("name", "is_active")


class CategoryForm(OwnerModelForm):
    class Meta:
        model = Category
        fields = ("name", "kind")


class TransactionForm(OwnerModelForm):
    class Meta:
        model = Transaction
        fields = ("account", "category", "amount", "date", "description")
        widgets = {
            "amount": forms.NumberInput(attrs={"step": "0.01"}),
            "date": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["account"].queryset = Account.objects.filter(
            owner=self.user,
            is_active=True,
        )
        self.fields["category"].queryset = Category.objects.filter(owner=self.user)


class BudgetForm(OwnerModelForm):
    class Meta:
        model = Budget
        fields = ("category", "year", "month", "limit_amount")
        widgets = {
            "limit_amount": forms.NumberInput(attrs={"step": "0.01"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.filter(
            owner=self.user,
            kind=Category.Kind.EXPENSE,
        )
