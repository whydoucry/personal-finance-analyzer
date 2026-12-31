from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError

from .models import Account, Budget, Category, Transaction


class OwnerModelForm(forms.ModelForm):
    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.instance.owner = user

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
        labels = {
            "name": "Название счёта",
            "is_active": "Счёт активен",
        }

    def clean_name(self):
        name = self.cleaned_data["name"]
        duplicate = Account.objects.filter(owner=self.user, name=name).exclude(
            pk=self.instance.pk
        )
        if duplicate.exists():
            raise ValidationError("У тебя уже есть счёт с таким названием.")
        return name


class CategoryForm(OwnerModelForm):
    class Meta:
        model = Category
        fields = ("name", "kind")
        labels = {
            "name": "Название категории",
            "kind": "Тип операции",
        }

    def clean(self):
        cleaned_data = super().clean()
        name = cleaned_data.get("name")
        kind = cleaned_data.get("kind")
        if name and kind:
            duplicate = Category.objects.filter(
                owner=self.user,
                name=name,
                kind=kind,
            ).exclude(pk=self.instance.pk)
            if duplicate.exists():
                self.add_error("name", "Такая категория этого типа уже существует.")
        return cleaned_data


class TransactionForm(OwnerModelForm):
    class Meta:
        model = Transaction
        fields = ("account", "category", "amount", "date", "description")
        labels = {
            "account": "Счёт",
            "category": "Категория",
            "amount": "Сумма, ₽",
            "date": "Дата",
            "description": "Комментарий",
        }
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
    year = forms.IntegerField(
        min_value=2000,
        max_value=2100,
        label="Год",
    )

    class Meta:
        model = Budget
        fields = ("category", "year", "month", "limit_amount")
        labels = {
            "category": "Категория расходов",
            "month": "Месяц",
            "limit_amount": "Лимит, ₽",
        }
        widgets = {
            "limit_amount": forms.NumberInput(attrs={"step": "0.01"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.filter(
            owner=self.user,
            kind=Category.Kind.EXPENSE,
        )

    def clean(self):
        cleaned_data = super().clean()
        category = cleaned_data.get("category")
        year = cleaned_data.get("year")
        month = cleaned_data.get("month")
        if category and year and month:
            duplicate = Budget.objects.filter(
                owner=self.user,
                category=category,
                year=year,
                month=month,
            ).exclude(pk=self.instance.pk)
            if duplicate.exists():
                self.add_error(
                    None,
                    "Лимит для этой категории и месяца уже задан.",
                )
        return cleaned_data


class ReportPeriodForm(forms.Form):
    MONTHS = (
        (1, "Январь"),
        (2, "Февраль"),
        (3, "Март"),
        (4, "Апрель"),
        (5, "Май"),
        (6, "Июнь"),
        (7, "Июль"),
        (8, "Август"),
        (9, "Сентябрь"),
        (10, "Октябрь"),
        (11, "Ноябрь"),
        (12, "Декабрь"),
    )

    year = forms.IntegerField(min_value=2000, max_value=2100, label="Год")
    month = forms.ChoiceField(choices=MONTHS, label="Месяц")


class SignUpForm(UserCreationForm):
    email = forms.EmailField(label="Электронная почта")

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "email")
        labels = {
            "username": "Имя пользователя",
        }
