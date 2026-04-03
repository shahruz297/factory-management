from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone
from decimal import Decimal
from .units import ALL_UNIT_CHOICES, get_unit_type, format_quantity, to_base


# ─── ROLES ───────────────────────────────────────────────────────────────────

SECTION_CHOICES = [
    ('prikhod', 'Приход'),
    ('sklad_syryo', 'Сырьевые ресурсы'),
    ('proizvodstvo', 'Производство'),
    ('gotovyy_sklad', 'Готовый склад'),
    ('optoviki', 'Оптовики'),
    ('postavshiki', 'Поставщики'),
    ('sotrudniki', 'Сотрудники'),
    ('otchet', 'Отчёт'),
    ('produkty', 'Продукты'),
    ('analitika', 'Аналитика'),
    ('roli', 'Роли'),
    ('users', 'Пользователи'),
]

SECTION_KEYS = [k for k, _ in SECTION_CHOICES]


class Role(models.Model):
    name = models.CharField(max_length=100, unique=True, verbose_name='Название роли')
    permissions = models.JSONField(default=list, verbose_name='Разрешённые разделы')

    class Meta:
        verbose_name = 'Роль'
        verbose_name_plural = 'Роли'

    def __str__(self):
        return self.name

    def has_permission(self, section):
        return section in self.permissions


# ─── CUSTOM USER ─────────────────────────────────────────────────────────────

class CustomUser(AbstractUser):
    phone = models.CharField(max_length=20, blank=True, verbose_name='Телефон')
    role = models.ForeignKey(Role, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='Роль')

    class Meta:
        verbose_name = 'Пользователь'
        verbose_name_plural = 'Пользователи'

    def has_section_access(self, section):
        if self.is_superuser:
            return True
        if self.role:
            return self.role.has_permission(section)
        return False

    def get_accessible_sections(self):
        if self.is_superuser:
            return SECTION_KEYS
        if self.role:
            return self.role.permissions
        return []


# ─── RAW MATERIALS ────────────────────────────────────────────────────────────

UNIT_TYPE_CHOICES = [('mass', 'Масса (г/кг/т)'), ('volume', 'Объём (мл/л)')]


class SyryoResource(models.Model):
    name = models.CharField(max_length=200, unique=True, verbose_name='Название сырья')
    unit_type = models.CharField(max_length=10, choices=UNIT_TYPE_CHOICES, default='mass', verbose_name='Тип единицы')

    class Meta:
        verbose_name = 'Вид сырья'
        verbose_name_plural = 'Виды сырья'
        ordering = ['name']

    def __str__(self):
        return self.name

    def total_remaining_base(self):
        from django.db.models import Sum
        result = self.incomes.filter(remaining_base__gt=0).aggregate(total=Sum('remaining_base'))['total']
        return result or Decimal('0')

    def total_remaining_formatted(self):
        return format_quantity(self.total_remaining_base(), self.unit_type)

    def last_price_per_base(self):
        last = self.incomes.order_by('-date').first()
        return last.price_per_base if last else Decimal('0')

    def last_price_formatted(self):
        """Return price per input unit of last income."""
        last = self.incomes.order_by('-date').first()
        if last:
            return f"{last.input_price_per_unit} тг/{last.input_unit}"
        return '—'


class SyryoIncome(models.Model):
    resource = models.ForeignKey(SyryoResource, on_delete=models.CASCADE, related_name='incomes', verbose_name='Сырьё')
    # Store in base units (g or ml)
    quantity_base = models.DecimalField(max_digits=18, decimal_places=4, verbose_name='Кол-во (базовые ед.)')
    remaining_base = models.DecimalField(max_digits=18, decimal_places=4, verbose_name='Остаток (базовые ед.)')
    price_per_base = models.DecimalField(max_digits=18, decimal_places=6, verbose_name='Цена за базовую ед.')
    # Original input for display
    input_quantity = models.DecimalField(max_digits=18, decimal_places=4, verbose_name='Введённое кол-во')
    input_unit = models.CharField(max_length=10, verbose_name='Единица ввода')
    input_price_per_unit = models.DecimalField(max_digits=18, decimal_places=2, verbose_name='Цена за ед. ввода')
    date = models.DateTimeField(default=timezone.now, verbose_name='Дата прихода')
    added_by = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, verbose_name='Кто добавил')
    postavshik = models.ForeignKey('Postavshik', on_delete=models.SET_NULL, null=True, blank=True, related_name='incomes', verbose_name='Поставщик')

    class Meta:
        verbose_name = 'Приход сырья'
        verbose_name_plural = 'Приходы сырья'
        ordering = ['date']

    def __str__(self):
        return f"{self.resource.name} — {self.input_quantity} {self.input_unit} ({self.date.strftime('%d.%m.%Y')})"

    def quantity_formatted(self):
        return format_quantity(self.quantity_base, self.resource.unit_type)

    def remaining_formatted(self):
        return format_quantity(self.remaining_base, self.resource.unit_type)

    def total_cost(self):
        return self.quantity_base * self.price_per_base

    def spent_base(self):
        return self.quantity_base - self.remaining_base

    def spent_formatted(self):
        return format_quantity(self.spent_base(), self.resource.unit_type)


# ─── PRODUCTS ─────────────────────────────────────────────────────────────────

class Product(models.Model):
    name = models.CharField(max_length=200, unique=True, verbose_name='Название продукта')
    unit = models.CharField(max_length=20, default='шт', verbose_name='Единица измерения')
    yield_amount = models.DecimalField(max_digits=18, decimal_places=4, default=1, verbose_name='Объем выхода')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Продукт'
        verbose_name_plural = 'Продукты'
        ordering = ['name']

    def __str__(self):
        return self.name


class ProductRecipeItem(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='recipe_items', verbose_name='Продукт')
    resource = models.ForeignKey(SyryoResource, on_delete=models.CASCADE, verbose_name='Сырьё')
    quantity_base = models.DecimalField(max_digits=18, decimal_places=4, verbose_name='Кол-во на 1 шт (базовые ед.)')
    input_quantity = models.DecimalField(max_digits=18, decimal_places=4, verbose_name='Введённое кол-во')
    input_unit = models.CharField(max_length=10, verbose_name='Единица ввода')

    class Meta:
        verbose_name = 'Ингредиент рецепта'
        verbose_name_plural = 'Ингредиенты рецепта'

    def __str__(self):
        return f"{self.product.name}: {self.resource.name} {self.input_quantity} {self.input_unit}/шт"

    def quantity_formatted(self):
        return format_quantity(self.quantity_base, self.resource.unit_type)


# ─── READY GOODS WAREHOUSE ────────────────────────────────────────────────────

class GotovyyTovar(models.Model):
    product = models.OneToOneField(Product, on_delete=models.CASCADE, related_name='stock', verbose_name='Продукт')
    quantity = models.DecimalField(max_digits=18, decimal_places=4, default=0, verbose_name='Кол-во (на складе)')

    class Meta:
        verbose_name = 'Готовый товар'
        verbose_name_plural = 'Готовые товары'

    def __str__(self):
        return f"{self.product.name}: {self.quantity} шт."


class ProductionLog(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, verbose_name='Продукт')
    quantity = models.DecimalField(max_digits=18, decimal_places=4, verbose_name='Произведено')
    produced_at = models.DateTimeField(default=timezone.now, verbose_name='Дата производства')
    produced_by = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, verbose_name='Кто произвёл')

    class Meta:
        verbose_name = 'Производство'
        verbose_name_plural = 'История производства'
        ordering = ['-produced_at']

    def __str__(self):
        return f"{self.product.name} × {self.quantity} шт. ({self.produced_at.strftime('%d.%m.%Y')})"


# ─── WHOLESALERS ──────────────────────────────────────────────────────────────

class Optovik(models.Model):
    name = models.CharField(max_length=200, verbose_name='Название / ФИО')
    phone = models.CharField(max_length=30, blank=True, verbose_name='Телефон')
    address = models.CharField(max_length=300, blank=True, verbose_name='Адрес')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Оптовик'
        verbose_name_plural = 'Оптовики'
        ordering = ['name']

    def __str__(self):
        return self.name

    def total_debt(self):
        from django.db.models import Sum, F
        sales = self.sales.all()
        total_amount = sales.aggregate(t=Sum(F('quantity') * F('price_per_unit')))['t'] or Decimal('0')
        total_paid = OptovikPayment.objects.filter(sale__optovik=self).aggregate(t=Sum('amount'))['t'] or Decimal('0')
        return max(total_amount - total_paid, Decimal('0'))

    def total_sales_amount(self):
        from django.db.models import Sum, F
        result = self.sales.aggregate(t=Sum(F('quantity') * F('price_per_unit')))['t']
        return result or Decimal('0')

    def total_paid(self):
        from django.db.models import Sum
        return OptovikPayment.objects.filter(sale__optovik=self).aggregate(t=Sum('amount'))['t'] or Decimal('0')


class OptovikSale(models.Model):
    optovik = models.ForeignKey(Optovik, on_delete=models.CASCADE, related_name='sales', verbose_name='Оптовик')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, verbose_name='Продукт')
    quantity = models.DecimalField(max_digits=18, decimal_places=4, verbose_name='Кол-во')
    price_per_unit = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Цена за шт. (тг)')
    date = models.DateTimeField(default=timezone.now, verbose_name='Дата продажи')
    added_by = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, verbose_name='Кто добавил')

    class Meta:
        verbose_name = 'Продажа оптовику'
        verbose_name_plural = 'Продажи оптовикам'
        ordering = ['-date']

    def __str__(self):
        return f"{self.optovik.name} — {self.product.name} × {self.quantity} шт."

    def total_amount(self):
        return self.quantity * self.price_per_unit

    def total_paid(self):
        return self.payments.aggregate(t=models.Sum('amount'))['t'] or Decimal('0')

    def remaining_debt(self):
        return max(self.total_amount() - self.total_paid(), Decimal('0'))

    def is_fully_paid(self):
        return self.remaining_debt() == 0


class OptovikPayment(models.Model):
    sale = models.ForeignKey(OptovikSale, on_delete=models.CASCADE, related_name='payments', verbose_name='Заказ')
    amount = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Сумма (тг)')
    date = models.DateTimeField(default=timezone.now, verbose_name='Дата оплаты')
    added_by = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, verbose_name='Кто принял')
    note = models.CharField(max_length=300, blank=True, verbose_name='Примечание')

    class Meta:
        verbose_name = 'Оплата'
        verbose_name_plural = 'Оплаты'
        ordering = ['-date']

    def __str__(self):
        return f"Оплата {self.amount} тг по заказу {self.sale}"


class OptovikDebtPayment(models.Model):
    """Прямое погашение долга оптовика (без привязки к конкретному заказу)."""
    optovik = models.ForeignKey(Optovik, on_delete=models.CASCADE, related_name='debt_payments', verbose_name='Оптовик')
    amount = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Сумма (тг)')
    date = models.DateTimeField(default=timezone.now, verbose_name='Дата')
    note = models.CharField(max_length=300, blank=True, verbose_name='Примечание')
    added_by = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, verbose_name='Кто принял')

    class Meta:
        verbose_name = 'Прямое погашение долга'
        verbose_name_plural = 'Прямые погашения долга'
        ordering = ['-date']

    def __str__(self):
        return f"{self.optovik.name}: погашено {self.amount} тг"


# ─── ПОСТАВЩИКИ СЫРЬЯ ────────────────────────────────────────────────────────

class Postavshik(models.Model):
    name = models.CharField(max_length=200, verbose_name='Название / ФИО')
    phone = models.CharField(max_length=30, blank=True, verbose_name='Телефон')
    address = models.CharField(max_length=300, blank=True, verbose_name='Адрес')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Поставщик сырья'
        verbose_name_plural = 'Поставщики сырья'
        ordering = ['name']

    def __str__(self):
        return self.name

    def total_debt(self):
        from django.db.models import Sum, F
        total_income = self.incomes.aggregate(t=Sum(F('quantity_base') * F('price_per_base')))['t'] or Decimal('0')
        total_paid = self.debt_payments.aggregate(t=Sum('amount'))['t'] or Decimal('0')
        return max(total_income - total_paid, Decimal('0'))

    def total_income_amount(self):
        from django.db.models import Sum, F
        result = self.incomes.aggregate(t=Sum(F('quantity_base') * F('price_per_base')))['t']
        return result or Decimal('0')

    def total_paid(self):
        from django.db.models import Sum
        return self.debt_payments.aggregate(t=Sum('amount'))['t'] or Decimal('0')

    def debt_days(self):
        debt = self.total_debt()
        if debt <= 0:
            return 0
        from django.utils import timezone
        total_paid = self.total_paid()
        incomes = self.incomes.order_by('date')
        accumulated = Decimal('0')
        debt_start_date = None
        
        for inc in incomes:
            inc_cost = inc.total_cost()
            accumulated += inc_cost
            if accumulated > total_paid:
                debt_start_date = inc.date
                break
                
        if not debt_start_date:
            return 0
            
        today = timezone.localdate()
        invoice_date = timezone.localdate(debt_start_date)
        days = (today - invoice_date).days
        return max(0, days)

    def debt_in_milk(self):
        debt = self.total_debt()
        if debt <= 0:
            return 0
        
        latest_price_obj = self.prices.first()
        if latest_price_obj and latest_price_obj.price > 0:
            return debt / latest_price_obj.price

        last_income = self.incomes.order_by('-date').first()
        if last_income and last_income.input_price_per_unit > 0:
            return debt / last_income.input_price_per_unit
            
        return 0

class PostavshikSyryoPrice(models.Model):
    postavshik = models.ForeignKey(Postavshik, on_delete=models.CASCADE, related_name='prices', verbose_name='Поставщик')
    resource = models.ForeignKey(SyryoResource, on_delete=models.CASCADE, verbose_name='Сырьё')
    price = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Цена за 1 ед.')

    class Meta:
        verbose_name = 'Прайс-лист поставщика'
        verbose_name_plural = 'Прайс-листы поставщиков'
        unique_together = ('postavshik', 'resource')

    def __str__(self):
        return f"{self.postavshik.name} — {self.resource.name}: {self.price} тг"

class PostavshikDebtPayment(models.Model):
    postavshik = models.ForeignKey(Postavshik, on_delete=models.CASCADE, related_name='debt_payments', verbose_name='Поставщик')
    amount = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Сумма (тг)')
    date = models.DateTimeField(default=timezone.now, verbose_name='Дата оплаты')
    note = models.CharField(max_length=300, blank=True, verbose_name='Примечание')
    added_by = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, verbose_name='Кто оплатил')

    class Meta:
        verbose_name = 'Оплата поставщику'
        verbose_name_plural = 'Оплаты поставщикам'
        ordering = ['-date']

    def __str__(self):
        return f"Оплата {self.amount} тг поставщику {self.postavshik.name}"

