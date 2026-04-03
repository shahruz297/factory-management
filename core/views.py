from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from django.db.models import Sum, F
from django.utils import timezone
from decimal import Decimal, InvalidOperation
import json

from .models import (
    SyryoResource, SyryoIncome, Product, ProductRecipeItem,
    GotovyyTovar, ProductionLog, Optovik, OptovikSale, OptovikPayment,
    OptovikDebtPayment, Postavshik, PostavshikSyryoPrice, PostavshikDebtPayment,
    Role, CustomUser, SECTION_CHOICES, SECTION_KEYS
)
from .units import (
    to_base, ALL_UNIT_CHOICES, MASS_UNIT_CHOICES, VOLUME_UNIT_CHOICES,
    get_unit_type, format_quantity, ALL_UNITS
)
from .fifo import produce_product, fifo_deduct


def get_nav_items(user):
    """Build sidebar nav based on user permissions."""
    all_sections = [
        ('prikhod', 'Приход', 'icon-prikhod'),
        ('sklad_syryo', 'Сырьевые ресурсы', 'icon-sklad'),
        ('proizvodstvo', 'Производство', 'icon-proizvodstvo'),
        ('gotovyy_sklad', 'Готовый склад', 'icon-gotovyy'),
        ('optoviki', 'Оптовики', 'icon-optoviki'),
        ('postavshiki', 'Поставщики', 'icon-box'),
        ('sotrudniki', 'Сотрудники', 'icon-sotrudniki'),
        ('otchet', 'Отчёт', 'icon-otchet'),
        ('analitika', 'Аналитика', 'icon-analitika'),
        ('produkty', 'Продукты', 'icon-produkty'),
        ('roli', 'Роли', 'icon-roli'),
        ('users', 'Пользователи', 'icon-users'),
    ]
    return [(key, label, icon) for key, label, icon in all_sections
            if user.has_section_access(key)]


# ─── HOME ─────────────────────────────────────────────────────────────────────

@login_required
def home(request):
    nav = get_nav_items(request.user)
    if nav:
        return redirect(nav[0][0])
    return render(request, 'home.html', {'nav_items': nav})


# ─── ПРИХОД ──────────────────────────────────────────────────────────────────

@login_required
def prikhod(request):
    resources = SyryoResource.objects.all()
    postavshiki = Postavshik.objects.all()

    incomes = SyryoIncome.objects.filter(remaining_base__gt=0).select_related('resource', 'added_by', 'postavshik').order_by('-date')
    
    filter_postavshik_id = request.GET.get('postavshik_id')
    if filter_postavshik_id:
        incomes = incomes.filter(postavshik_id=filter_postavshik_id)
        
    incomes = incomes[:100]

    prices_data = {}
    for p in PostavshikSyryoPrice.objects.all():
        if p.postavshik_id not in prices_data:
            prices_data[p.postavshik_id] = {}
        prices_data[p.postavshik_id][p.resource_id] = str(p.price)

    if request.method == 'POST':
        resource_id = request.POST.get('resource_id')
        postavshik_id = request.POST.get('postavshik_id')
        unit_type = request.POST.get('unit_type', 'mass')
        input_qty = request.POST.get('input_quantity', '').strip()
        input_unit = request.POST.get('input_unit', 'кг')
        input_price = request.POST.get('input_price', '').strip()

        try:
            input_qty = Decimal(input_qty)
            input_price = Decimal(input_price)
        except (InvalidOperation, ValueError):
            messages.error(request, 'Неверный формат числа.')
            return redirect('prikhod')

        if not resource_id:
            messages.error(request, 'Выберите сырьё.')
            return redirect('prikhod')
        resource = get_object_or_404(SyryoResource, pk=resource_id)

        # Convert to base
        qty_base = to_base(input_qty, input_unit)
        # price_per_base = price_per_input_unit / factor_of_input_unit
        factor = ALL_UNITS.get(input_unit, Decimal('1'))
        price_per_base = input_price / factor

        postavshik = None
        if postavshik_id:
            postavshik = get_object_or_404(Postavshik, pk=postavshik_id)

        SyryoIncome.objects.create(
            resource=resource,
            quantity_base=qty_base,
            remaining_base=qty_base,
            price_per_base=price_per_base,
            input_quantity=input_qty,
            input_unit=input_unit,
            input_price_per_unit=input_price,
            added_by=request.user,
            postavshik=postavshik,
        )
        messages.success(request, f'Приход добавлен: {resource.name} {input_qty} {input_unit}')
        return redirect('prikhod')

    return render(request, 'prikhod/prikhod.html', {
        'resources': resources,
        'incomes': incomes,
        'postavshiki': postavshiki,
        'prices_data': json.dumps(prices_data),
        'mass_units': MASS_UNIT_CHOICES,
        'volume_units': VOLUME_UNIT_CHOICES,
        'nav_items': get_nav_items(request.user),
        'active_section': 'prikhod',
    })


# ─── СКЛАД СЫРЬЁ ──────────────────────────────────────────────────────────────

@login_required
def sklad_syryo(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_resource':
            name = request.POST.get('name', '').strip()
            unit_type = request.POST.get('unit_type', 'mass')
            if not name:
                messages.error(request, 'Введите название сырья.')
            else:
                res, created = SyryoResource.objects.get_or_create(
                    name=name, defaults={'unit_type': unit_type}
                )
                if created:
                    messages.success(request, f'Сырьё "{name}" добавлено.')
                else:
                    messages.warning(request, f'Сырьё "{name}" уже существует, вы можете использовать его в Приходе.')
        elif action == 'edit_resource':
            rid = request.POST.get('resource_id')
            name = request.POST.get('name', '').strip()
            if name:
                res = get_object_or_404(SyryoResource, pk=rid)
                res.name = name
                res.save()
                messages.success(request, f'Название изменено на "{name}".')
        elif action == 'delete_resource':
            rid = request.POST.get('resource_id')
            SyryoResource.objects.filter(pk=rid).delete()
            messages.success(request, 'Сырьё удалено.')
        return redirect('sklad_syryo')

    resources = SyryoResource.objects.all()
    resource_data = []
    for r in resources:
        resource_data.append({
            'resource': r,
            'total_remaining': r.total_remaining_formatted(),
            'last_price': r.last_price_formatted(),
            'total_remaining_base': r.total_remaining_base(),
        })

    return render(request, 'sklad_syryo/sklad_syryo.html', {
        'resource_data': resource_data,
        'nav_items': get_nav_items(request.user),
        'active_section': 'sklad_syryo',
    })


@login_required
def sklad_syryo_detail(request, resource_id):
    resource = get_object_or_404(SyryoResource, pk=resource_id)
    incomes = resource.incomes.order_by('date')
    batches = []
    for inc in incomes:
        batches.append({
            'income': inc,
            'quantity_fmt': inc.quantity_formatted(),
            'remaining_fmt': inc.remaining_formatted(),
            'spent_fmt': inc.spent_formatted(),
            'price_display': f"{inc.input_price_per_unit} тг/{inc.input_unit}",
            'total_cost': inc.total_cost(),
            'is_exhausted': inc.remaining_base <= 0,
        })
    return JsonResponse({
        'resource_name': resource.name,
        'batches': [{
            'date': b['income'].date.strftime('%d.%m.%Y %H:%M'),
            'quantity_fmt': b['quantity_fmt'],
            'remaining_fmt': b['remaining_fmt'],
            'spent_fmt': b['spent_fmt'],
            'price_display': b['price_display'],
            'total_cost': str(b['total_cost']),
            'is_exhausted': b['is_exhausted'],
            'added_by': b['income'].added_by.username if b['income'].added_by else '—',
        } for b in batches]
    })


# ─── ПРОДУКТЫ ────────────────────────────────────────────────────────────────

@login_required
def produkty(request):
    products = Product.objects.all()
    resources = SyryoResource.objects.all()

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_product':
            name = request.POST.get('name', '').strip()
            unit = request.POST.get('unit', 'шт').strip()
            
            if not name:
                messages.error(request, 'Введите название продукта.')
                return redirect('produkty')

            product, created = Product.objects.get_or_create(name=name, defaults={'unit': unit})
            if not created:
                messages.warning(request, f'Продукт "{name}" уже существует.')
            else:
                messages.success(request, f'Продукт "{name}" добавлен.')

        elif action == 'edit_product':
            pid = request.POST.get('product_id')
            name = request.POST.get('name', '').strip()
            unit = request.POST.get('unit', 'шт').strip()
            
            if not name:
                messages.error(request, 'Введите название продукта.')
                return redirect('produkty')
            
            product = get_object_or_404(Product, pk=pid)
            product.name = name
            product.unit = unit
            product.save()

            messages.success(request, f'Продукт "{name}" успешно обновлен.')

        elif action == 'delete_product':
            pid = request.POST.get('product_id')
            Product.objects.filter(pk=pid).delete()
            messages.success(request, 'Продукт удалён.')
        return redirect('produkty')

    return render(request, 'produkty/produkty.html', {
        'products': products,
        'resources': resources,
        'all_units': ALL_UNIT_CHOICES,
        'nav_items': get_nav_items(request.user),
        'active_section': 'produkty',
    })


# ─── ГОТОВЫЙ СКЛАД ───────────────────────────────────────────────────────────

@login_required
def gotovyy_sklad(request):
    products = Product.objects.prefetch_related('stock').all()
    stock_data = []
    for p in products:
        try:
            qty = p.stock.quantity
        except GotovyyTovar.DoesNotExist:
            qty = 0
        stock_data.append({'product': p, 'quantity': qty})

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'write_off':
            product_id = request.POST.get('product_id')
            qty_str = request.POST.get('quantity', '').strip()
            try:
                qty = Decimal(qty_str)
                if qty <= 0:
                    raise ValueError
            except:
                messages.error(request, 'Введите корректное количество.')
                return redirect('gotovyy_sklad')
            product = get_object_or_404(Product, pk=product_id)
            try:
                stock = product.stock
                if stock.quantity >= qty:
                    stock.quantity -= qty
                    stock.save()
                    messages.success(request, f'Списано: {product.name} × {qty} {product.unit}.')
                else:
                    messages.error(request, 'Недостаточно товара на складе для списания.')
            except:
                pass
        elif action == 'produce':
            product_id = request.POST.get('product_id')
            qty_produced_str = request.POST.get('quantity_produced', '').strip()
            resource_id = request.POST.get('resource_id')
            qty_used_str = request.POST.get('quantity_used', '').strip()
            used_unit = request.POST.get('used_unit', 'кг')

            try:
                qty_produced = Decimal(qty_produced_str)
                qty_used = Decimal(qty_used_str)
                if qty_produced <= 0 or qty_used <= 0:
                    raise ValueError
            except (ValueError, InvalidOperation):
                messages.error(request, 'Введите корректные числа для объемов.')
                return redirect('gotovyy_sklad')

            product = get_object_or_404(Product, pk=product_id)
            resource = get_object_or_404(SyryoResource, pk=resource_id)

            # Deduct from Sklad Syryo by FIFO
            qty_base_used = to_base(qty_used, used_unit)
            from .fifo import fifo_deduct
            _, err = fifo_deduct(resource, qty_base_used)
            if err:
                messages.error(request, err)
                return redirect('gotovyy_sklad')

            # Add to GotovyySklad
            stock, _ = GotovyyTovar.objects.get_or_create(product=product)
            stock.quantity += qty_produced
            stock.save()

            # Record Log
            from django.utils import timezone
            import datetime
            today = timezone.localdate()
            dt_from = timezone.make_aware(datetime.datetime.combine(today, datetime.time.min))
            dt_to = timezone.make_aware(datetime.datetime.combine(today, datetime.time.max))
            log = ProductionLog.objects.filter(
                product=product,
                produced_at__range=(dt_from, dt_to)
            ).first()
            if log:
                log.quantity += qty_produced
                log.produced_at = timezone.now()
                log.produced_by = request.user
                log.save()
            else:
                ProductionLog.objects.create(product=product, quantity=qty_produced, produced_by=request.user)

            messages.success(request, f'Произведено: {product.name} × {qty_produced} {product.unit} (затрачено {resource.name} {qty_used} {used_unit}).')

        return redirect('gotovyy_sklad')

    resources = SyryoResource.objects.all()

    return render(request, 'gotovyy_sklad/gotovyy_sklad.html', {
        'resources': resources,
        'stock_data': stock_data,
        'products': products,
        'nav_items': get_nav_items(request.user),
        'active_section': 'gotovyy_sklad',
        'mass_units': MASS_UNIT_CHOICES,
        'volume_units': VOLUME_UNIT_CHOICES,
    })

# ─── ПРОИЗВОДСТВО ──────────────────────────────────────────────────────────

@login_required
def proizvodstvo(request):
    products = Product.objects.prefetch_related('recipe_items__resource').all()
    logs = ProductionLog.objects.select_related('product', 'produced_by').order_by('-produced_at')[:200]

    if request.method == 'POST':
        product_id = request.POST.get('product_id')
        qty_str = request.POST.get('quantity', '').strip()
        try:
            qty = Decimal(qty_str)
            if qty <= 0:
                raise ValueError
        except (ValueError, TypeError):
            messages.error(request, 'Введите корректное количество.')
            return redirect('proizvodstvo')

        product = get_object_or_404(Product, pk=product_id)
        success, error = produce_product(product, qty, request.user)
        if success:
            messages.success(request, f'Произведено: {product.name} × {qty} {product.unit}.')
        else:
            messages.error(request, f'Ошибка: {error}')
        return redirect('proizvodstvo')

    return render(request, 'proizvodstvo/proizvodstvo.html', {
        'logs': logs,
        'products': products,
        'nav_items': get_nav_items(request.user),
        'active_section': 'proizvodstvo',
    })


@login_required
def gotovyy_sklad_log(request):
    logs = ProductionLog.objects.select_related('product', 'produced_by').order_by('-produced_at')[:50]
    return JsonResponse({
        'logs': [{
            'product': l.product.name,
            'quantity': l.quantity,
            'date': l.produced_at.strftime('%d.%m.%Y %H:%M'),
            'by': l.produced_by.username if l.produced_by else '—',
        } for l in logs]
    })


# ─── ПОСТАВЩИКИ СЫРЬЯ ────────────────────────────────────────────────────────

@login_required
def postavshiki(request):
    from datetime import date, datetime as dt
    from django.utils.timezone import make_aware

    date_from_str = request.GET.get('date_from')
    date_to_str = request.GET.get('date_to')

    today = date.today()
    try:
        date_from = dt.strptime(date_from_str, '%Y-%m-%d').date() if date_from_str else today.replace(day=1)
        date_to = dt.strptime(date_to_str, '%Y-%m-%d').date() if date_to_str else today
    except ValueError:
        date_from = today.replace(day=1)
        date_to = today

    dt_from = make_aware(dt.combine(date_from, dt.min.time()))
    dt_to = make_aware(dt.combine(date_to, dt.max.time()))

    postavshiki_list = Postavshik.objects.all()
    postavshik_data = []
    total_incomes_global = Decimal('0')
    total_debt_global = Decimal('0')

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_postavshik':
            name = request.POST.get('name', '').strip()
            phone = request.POST.get('phone', '').strip()
            address = request.POST.get('address', '').strip()
            if not name:
                messages.error(request, 'Введите название поставщика.')
            else:
                Postavshik.objects.create(name=name, phone=phone, address=address)
                messages.success(request, f'Поставщик "{name}" добавлен.')

        elif action == 'add_debt_payment':
            pid = request.POST.get('postavshik_id')
            amount_str = request.POST.get('amount', '').strip()
            note = request.POST.get('note', '').strip()
            try:
                amount = Decimal(amount_str)
                if amount <= 0:
                    raise ValueError
            except (InvalidOperation, ValueError):
                messages.error(request, 'Неверная сумма.')
                return redirect('postavshiki')
            postavshik = get_object_or_404(Postavshik, pk=pid)
            
            PostavshikDebtPayment.objects.create(
                postavshik=postavshik,
                amount=amount,
                note=note,
                added_by=request.user,
            )
            messages.success(request, f'Долг уменьшен на {amount} тг.')

        elif action == 'add_price':
            pid = request.POST.get('postavshik_id')
            rid = request.POST.get('resource_id')
            price_str = request.POST.get('price', '').strip()
            try:
                price = Decimal(price_str)
            except:
                messages.error(request, 'Неверная цена.')
                return redirect('postavshiki')
            postavshik = get_object_or_404(Postavshik, pk=pid)
            resource = get_object_or_404(SyryoResource, pk=rid)
            
            p, created = PostavshikSyryoPrice.objects.update_or_create(
                postavshik=postavshik,
                resource=resource,
                defaults={'price': price}
            )
            messages.success(request, f'Прайс обновлён: {resource.name} по {price} тг/ед.')

        elif action == 'delete_price':
            price_id = request.POST.get('price_id')
            PostavshikSyryoPrice.objects.filter(pk=price_id).delete()
            messages.success(request, 'Цена удалена из прайс-листа.')

        elif action == 'delete_postavshik':
            pid = request.POST.get('postavshik_id')
            Postavshik.objects.filter(pk=pid).delete()
            messages.success(request, 'Поставщик удалён.')

        return redirect('postavshiki')

    from django.db.models import Sum, F
    for p in postavshiki_list:
        inc_qs = p.incomes.filter(date__range=(dt_from, dt_to))
        pay_qs = p.debt_payments.filter(date__range=(dt_from, dt_to))
        
        income = inc_qs.aggregate(t=Sum(F('quantity_base') * F('price_per_base')))['t'] or Decimal('0')
        paid = pay_qs.aggregate(t=Sum('amount'))['t'] or Decimal('0')
        debt = p.total_debt()
        
        total_incomes_global += income
        total_debt_global += debt
        postavshik_data.append({
            'postavshik': p,
            'total_debt': debt,
            'total_incomes': income,
            'total_paid': paid,
            'debt_days': p.debt_days(),
            'debt_in_milk': p.debt_in_milk(),
        })

    resources = SyryoResource.objects.all()

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_postavshik':
            name = request.POST.get('name', '').strip()
            phone = request.POST.get('phone', '').strip()
            address = request.POST.get('address', '').strip()
            if not name:
                messages.error(request, 'Введите название поставщика.')
            else:
                Postavshik.objects.create(name=name, phone=phone, address=address)
                messages.success(request, f'Поставщик "{name}" добавлен.')

        elif action == 'add_debt_payment':
            pid = request.POST.get('postavshik_id')
            amount_str = request.POST.get('amount', '').strip()
            note = request.POST.get('note', '').strip()
            try:
                amount = Decimal(amount_str)
                if amount <= 0:
                    raise ValueError
            except (InvalidOperation, ValueError):
                messages.error(request, 'Неверная сумма.')
                return redirect('postavshiki')
            postavshik = get_object_or_404(Postavshik, pk=pid)
            
            PostavshikDebtPayment.objects.create(
                postavshik=postavshik,
                amount=amount,
                note=note,
                added_by=request.user,
            )
            messages.success(request, f'Долг уменьшен на {amount} тг.')

        elif action == 'add_price':
            pid = request.POST.get('postavshik_id')
            rid = request.POST.get('resource_id')
            price_str = request.POST.get('price', '').strip()
            try:
                price = Decimal(price_str)
            except:
                messages.error(request, 'Неверная цена.')
                return redirect('postavshiki')
            postavshik = get_object_or_404(Postavshik, pk=pid)
            resource = get_object_or_404(SyryoResource, pk=rid)
            
            p, created = PostavshikSyryoPrice.objects.update_or_create(
                postavshik=postavshik,
                resource=resource,
                defaults={'price': price}
            )
            messages.success(request, f'Прайс обновлён: {resource.name} по {price} тг/ед.')

        elif action == 'delete_price':
            price_id = request.POST.get('price_id')
            PostavshikSyryoPrice.objects.filter(pk=price_id).delete()
            messages.success(request, 'Цена удалена из прайс-листа.')

        elif action == 'delete_postavshik':
            pid = request.POST.get('postavshik_id')
            Postavshik.objects.filter(pk=pid).delete()
            messages.success(request, 'Поставщик удалён.')

        return redirect('postavshiki')

    return render(request, 'postavshiki/postavshiki.html', {
        'postavshik_data': postavshik_data,
        'total_incomes_global': total_incomes_global,
        'total_debt_global': total_debt_global,
        'resources': resources,
        'date_from': date_from,
        'date_to': date_to,
        'nav_items': get_nav_items(request.user),
        'active_section': 'postavshiki',
    })

@login_required
def postavshik_detail(request, postavshik_id):
    p = get_object_or_404(Postavshik, pk=postavshik_id)
    incomes = p.incomes.select_related('resource', 'added_by').order_by('-date')
    income_data = [{
        'id': inc.id,
        'resource': inc.resource.name,
        'quantity': f"{inc.input_quantity} {inc.input_unit}",
        'price_per_unit': str(inc.input_price_per_unit),
        'total': str(inc.total_cost()),
        'date': inc.date.strftime('%d.%m.%Y %H:%M'),
        'by': inc.added_by.username if inc.added_by else '—',
    } for inc in incomes]
    
    debt_payments = p.debt_payments.select_related('added_by').order_by('-date')
    debt_payment_data = [{
        'amount': str(dp.amount),
        'date': dp.date.strftime('%d.%m.%Y %H:%M'),
        'note': dp.note,
        'by': dp.added_by.username if dp.added_by else '—',
    } for dp in debt_payments]

    prices = p.prices.select_related('resource').all()
    prices_data = [{
        'id': pr.id,
        'resource': pr.resource.name,
        'price': str(pr.price),
    } for pr in prices]

    return JsonResponse({
        'name': p.name,
        'phone': p.phone,
        'postavshik_id': p.id,
        'total_debt': str(p.total_debt()),
        'debt_days': p.debt_days(),
        'total_incomes': str(p.total_income_amount()),
        'total_paid': str(p.total_paid()),
        'incomes': income_data,
        'debt_payments': debt_payment_data,
        'prices': prices_data,
    })


# ─── ОПТОВИКИ ────────────────────────────────────────────────────────────────

@login_required
def optoviki(request):
    from datetime import date, datetime as dt
    from django.utils.timezone import make_aware

    date_from_str = request.GET.get('date_from')
    date_to_str = request.GET.get('date_to')

    today = date.today()
    try:
        date_from = dt.strptime(date_from_str, '%Y-%m-%d').date() if date_from_str else today.replace(day=1)
        date_to = dt.strptime(date_to_str, '%Y-%m-%d').date() if date_to_str else today
    except ValueError:
        date_from = today.replace(day=1)
        date_to = today

    dt_from = make_aware(dt.combine(date_from, dt.min.time()))
    dt_to = make_aware(dt.combine(date_to, dt.max.time()))

    optoviki_list = Optovik.objects.all()
    optovik_data = []
    total_sales_global = Decimal('0')
    total_debt_global = Decimal('0')
    
    products = Product.objects.all()

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_optovik':
            name = request.POST.get('name', '').strip()
            phone = request.POST.get('phone', '').strip()
            address = request.POST.get('address', '').strip()
            if not name:
                messages.error(request, 'Введите название оптовика.')
            else:
                Optovik.objects.create(name=name, phone=phone, address=address)
                messages.success(request, f'Оптовик "{name}" добавлен.')

        elif action == 'add_sale':
            optovik_id = request.POST.get('optovik_id')
            product_id = request.POST.get('product_id')
            qty_str = request.POST.get('quantity', '').strip()
            price_str = request.POST.get('price_per_unit', '').strip()
            paid_str = request.POST.get('amount_paid', '0').strip() or '0'
            try:
                qty = int(qty_str)
                price = Decimal(price_str)
                paid = Decimal(paid_str)
            except (ValueError, InvalidOperation):
                messages.error(request, 'Неверный формат числа.')
                return redirect('optoviki')

            optovik = get_object_or_404(Optovik, pk=optovik_id)
            product = get_object_or_404(Product, pk=product_id)

            # Deduct from готовый склад
            try:
                stock = GotovyyTovar.objects.get(product=product)
                if stock.quantity < qty:
                    messages.error(request, f'Нет {qty} шт. на складе. Доступно: {stock.quantity} шт.')
                    return redirect('optoviki')
                stock.quantity -= qty
                stock.save()
            except GotovyyTovar.DoesNotExist:
                messages.error(request, 'Товар отсутствует на складе.')
                return redirect('optoviki')

            sale = OptovikSale.objects.create(
                optovik=optovik,
                product=product,
                quantity=qty,
                price_per_unit=price,
                added_by=request.user,
            )
            if paid > 0:
                OptovikPayment.objects.create(sale=sale, amount=min(paid, sale.total_amount()), added_by=request.user)
            messages.success(request, f'Продажа добавлена: {product.name} × {qty} шт. — {o.name if (o := optovik) else ""}')

        elif action == 'add_payment':
            sale_id = request.POST.get('sale_id')
            amount_str = request.POST.get('amount', '').strip()
            note = request.POST.get('note', '').strip()
            try:
                amount = Decimal(amount_str)
            except (InvalidOperation, ValueError):
                messages.error(request, 'Неверная сумма.')
                return redirect('optoviki')
            sale = get_object_or_404(OptovikSale, pk=sale_id)
            OptovikPayment.objects.create(sale=sale, amount=amount, added_by=request.user, note=note)
            messages.success(request, f'Оплата {amount} тг принята.')

        elif action == 'add_debt_payment':
            oid = request.POST.get('optovik_id')
            amount_str = request.POST.get('amount', '').strip()
            note = request.POST.get('note', '').strip()
            try:
                amount = Decimal(amount_str)
                if amount <= 0:
                    raise ValueError
            except (InvalidOperation, ValueError):
                messages.error(request, 'Неверная сумма.')
                return redirect('optoviki')
            optovik = get_object_or_404(Optovik, pk=oid)
            current_debt = optovik.total_debt()
            if amount > current_debt:
                messages.error(request, f'Сумма превышает долг ({current_debt} тг).')
                return redirect('optoviki')

            remaining_payment = amount
            for sale in optovik.sales.order_by('date'):
                if remaining_payment <= 0:
                    break
                debt = sale.remaining_debt()
                if debt > 0:
                    pay_amount = min(debt, remaining_payment)
                    OptovikPayment.objects.create(
                        sale=sale,
                        amount=pay_amount,
                        added_by=request.user,
                        note=f"От общего погашения: {note}" if note else "Общее погашение долга"
                    )
                    remaining_payment -= pay_amount

            OptovikDebtPayment.objects.create(
                optovik=optovik,
                amount=amount,
                note=note,
                added_by=request.user,
            )
            messages.success(request, f'Долг уменьшен на {amount} тг.')

        elif action == 'delete_optovik':
            oid = request.POST.get('optovik_id')
            Optovik.objects.filter(pk=oid).delete()
            messages.success(request, 'Оптовик удалён.')

        return redirect('optoviki')

    from django.db.models import Sum, F
    for o in optoviki_list:
        sales_qs = o.sales.filter(date__range=(dt_from, dt_to))
        pay_qs = OptovikPayment.objects.filter(sale__optovik=o, date__range=(dt_from, dt_to))
        
        sales_amount = sales_qs.aggregate(t=Sum(F('quantity') * F('price_per_unit')))['t'] or Decimal('0')
        paid = pay_qs.aggregate(t=Sum('amount'))['t'] or Decimal('0')
        debt = o.total_debt()
        
        total_sales_global += sales_amount
        total_debt_global += debt
        optovik_data.append({
            'optovik': o,
            'total_debt': debt,
            'total_sales': sales_amount,
            'total_paid': paid,
            'total_sales_amount': sales_amount,
        })

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_optovik':
            name = request.POST.get('name', '').strip()
            phone = request.POST.get('phone', '').strip()
            address = request.POST.get('address', '').strip()
            if not name:
                messages.error(request, 'Введите название оптовика.')
            else:
                Optovik.objects.create(name=name, phone=phone, address=address)
                messages.success(request, f'Оптовик "{name}" добавлен.')

        elif action == 'add_sale':
            optovik_id = request.POST.get('optovik_id')
            product_id = request.POST.get('product_id')
            qty_str = request.POST.get('quantity', '').strip()
            price_str = request.POST.get('price_per_unit', '').strip()
            paid_str = request.POST.get('amount_paid', '0').strip() or '0'
            try:
                qty = int(qty_str)
                price = Decimal(price_str)
                paid = Decimal(paid_str)
            except (ValueError, InvalidOperation):
                messages.error(request, 'Неверный формат числа.')
                return redirect('optoviki')

            optovik = get_object_or_404(Optovik, pk=optovik_id)
            product = get_object_or_404(Product, pk=product_id)

            # Deduct from готовый склад
            try:
                stock = GotovyyTovar.objects.get(product=product)
                if stock.quantity < qty:
                    messages.error(request, f'Нет {qty} шт. на складе. Доступно: {stock.quantity} шт.')
                    return redirect('optoviki')
                stock.quantity -= qty
                stock.save()
            except GotovyyTovar.DoesNotExist:
                messages.error(request, 'Товар отсутствует на складе.')
                return redirect('optoviki')

            sale = OptovikSale.objects.create(
                optovik=optovik,
                product=product,
                quantity=qty,
                price_per_unit=price,
                added_by=request.user,
            )
            if paid > 0:
                OptovikPayment.objects.create(sale=sale, amount=min(paid, sale.total_amount()), added_by=request.user)
            messages.success(request, f'Продажа добавлена: {product.name} × {qty} шт. — {o.name if (o := optovik) else ""}')

        elif action == 'add_payment':
            sale_id = request.POST.get('sale_id')
            amount_str = request.POST.get('amount', '').strip()
            note = request.POST.get('note', '').strip()
            try:
                amount = Decimal(amount_str)
            except (InvalidOperation, ValueError):
                messages.error(request, 'Неверная сумма.')
                return redirect('optoviki')
            sale = get_object_or_404(OptovikSale, pk=sale_id)
            OptovikPayment.objects.create(sale=sale, amount=amount, added_by=request.user, note=note)
            messages.success(request, f'Оплата {amount} тг принята.')

        elif action == 'add_debt_payment':
            oid = request.POST.get('optovik_id')
            amount_str = request.POST.get('amount', '').strip()
            note = request.POST.get('note', '').strip()
            try:
                amount = Decimal(amount_str)
                if amount <= 0:
                    raise ValueError
            except (InvalidOperation, ValueError):
                messages.error(request, 'Неверная сумма.')
                return redirect('optoviki')
            optovik = get_object_or_404(Optovik, pk=oid)
            current_debt = optovik.total_debt()
            if amount > current_debt:
                messages.error(request, f'Сумма превышает долг ({current_debt} тг).')
                return redirect('optoviki')

            remaining_payment = amount
            for sale in optovik.sales.order_by('date'):
                if remaining_payment <= 0:
                    break
                debt = sale.remaining_debt()
                if debt > 0:
                    pay_amount = min(debt, remaining_payment)
                    OptovikPayment.objects.create(
                        sale=sale,
                        amount=pay_amount,
                        added_by=request.user,
                        note=f"От общего погашения: {note}" if note else "Общее погашение долга"
                    )
                    remaining_payment -= pay_amount

            OptovikDebtPayment.objects.create(
                optovik=optovik,
                amount=amount,
                note=note,
                added_by=request.user,
            )
            messages.success(request, f'Долг уменьшен на {amount} тг.')

        elif action == 'delete_optovik':
            oid = request.POST.get('optovik_id')
            Optovik.objects.filter(pk=oid).delete()
            messages.success(request, 'Оптовик удалён.')

        return redirect('optoviki')

    return render(request, 'optoviki/optoviki.html', {
        'optovik_data': optovik_data,
        'total_sales_global': total_sales_global,
        'total_debt_global': total_debt_global,
        'products': products,
        'date_from': date_from,
        'date_to': date_to,
        'nav_items': get_nav_items(request.user),
        'active_section': 'optoviki',
    })


@login_required
def optovik_detail(request, optovik_id):
    optovik = get_object_or_404(Optovik, pk=optovik_id)
    sales = optovik.sales.select_related('product', 'added_by').prefetch_related('payments').order_by('-date')
    sale_data = [{
        'id': s.id,
        'product': s.product.name,
        'quantity': s.quantity,
        'price_per_unit': str(s.price_per_unit),
        'total': str(s.total_amount()),
        'paid': str(s.total_paid()),
        'debt': str(s.remaining_debt()),
        'is_paid': s.is_fully_paid(),
        'date': s.date.strftime('%d.%m.%Y'),
        'by': s.added_by.username if s.added_by else '—',
        'payments': [{'amount': str(p.amount), 'date': p.date.strftime('%d.%m.%Y'), 'note': p.note} for p in s.payments.all()],
    } for s in sales]
    debt_payments = optovik.debt_payments.select_related('added_by').order_by('-date')
    debt_payment_data = [{
        'amount': str(dp.amount),
        'date': dp.date.strftime('%d.%m.%Y %H:%M'),
        'note': dp.note,
        'by': dp.added_by.username if dp.added_by else '—',
    } for dp in debt_payments]

    return JsonResponse({
        'name': optovik.name,
        'phone': optovik.phone,
        'optovik_id': optovik.id,
        'total_debt': str(optovik.total_debt()),
        'total_sales': str(optovik.total_sales_amount()),
        'total_paid': str(optovik.total_paid()),
        'sales': sale_data,
        'debt_payments': debt_payment_data,
    })


# ─── СОТРУДНИКИ ──────────────────────────────────────────────────────────────

@login_required
def sotrudniki(request):
    users = CustomUser.objects.select_related('role').filter(is_superuser=False).order_by('username')
    return render(request, 'sotrudniki/sotrudniki.html', {
        'users': users,
        'nav_items': get_nav_items(request.user),
        'active_section': 'sotrudniki',
    })


# ─── ОТЧЁТ ───────────────────────────────────────────────────────────────────

@login_required
def otchet(request):
    from datetime import date, timedelta
    date_from_str = request.GET.get('date_from')
    date_to_str = request.GET.get('date_to')
    postavshik_id = request.GET.get('postavshik_id')
    optovik_id = request.GET.get('optovik_id')

    today = date.today()
    
    def get_prev_month(d):
        import calendar
        m = d.month - 1
        y = d.year
        if m == 0:
            m = 12
            y -= 1
        day = min(d.day, calendar.monthrange(y, m)[1])
        return d.replace(year=y, month=m, day=day)

    try:
        from datetime import datetime
        date_from = datetime.strptime(date_from_str, '%Y-%m-%d').date() if date_from_str else get_prev_month(today)
        date_to = datetime.strptime(date_to_str, '%Y-%m-%d').date() if date_to_str else today
    except ValueError:
        date_from = get_prev_month(today)
        date_to = today

    from django.utils.timezone import make_aware
    from datetime import datetime as dt
    dt_from = make_aware(dt.combine(date_from, dt.min.time()))
    dt_to = make_aware(dt.combine(date_to, dt.max.time()))

    # Приходы
    incomes = SyryoIncome.objects.filter(date__range=(dt_from, dt_to))
    if postavshik_id:
        incomes = incomes.filter(postavshik_id=postavshik_id)
    total_income_cost = sum(i.quantity_base * i.price_per_base for i in incomes)

    # Продажи
    sales = OptovikSale.objects.filter(date__range=(dt_from, dt_to)).select_related('product', 'optovik')
    if optovik_id:
        sales = sales.filter(optovik_id=optovik_id)
    total_sales_revenue = sum(s.total_amount() for s in sales)

    # Долги поставщикам
    all_postavshiki = Postavshik.objects.all()
    if postavshik_id:
        all_postavshiki = all_postavshiki.filter(id=postavshik_id)
    total_postavshik_debt = sum(p.total_debt() for p in all_postavshiki)

    # Долги оптовиков
    all_optoviki = Optovik.objects.all()
    if optovik_id:
        all_optoviki = all_optoviki.filter(id=optovik_id)
    total_debt = sum(o.total_debt() for o in all_optoviki)

    # Per product stats
    product_stats = {}
    for sale in sales:
        pid = sale.product.id
        if pid not in product_stats:
            product_stats[pid] = {'name': sale.product.name, 'qty': 0, 'revenue': Decimal('0'), 'cost': Decimal('0')}
        product_stats[pid]['qty'] += sale.quantity
        product_stats[pid]['revenue'] += sale.total_amount()

    # Estimate cost using recipe + average FIFO price (simplified)
    for pid, stat in product_stats.items():
        current_cost = Decimal('0')
        try:
            product = Product.objects.get(pk=pid)
            for item in product.recipe_items.all():
                # Use average price of all incomes for this resource
                avg = SyryoIncome.objects.filter(resource=item.resource).aggregate(
                    total_base=Sum('quantity_base'),
                    total_cost=Sum(F('quantity_base') * F('price_per_base'))
                )
                if avg['total_base'] and avg['total_base'] > Decimal('0'):
                    avg_price = Decimal(str(avg['total_cost'])) / Decimal(str(avg['total_base']))
                    current_cost += avg_price * Decimal(str(item.quantity_base)) * Decimal(str(stat['qty']))
        except Product.DoesNotExist:
            pass
            
        # Strongly type and assign
        stat['cost'] = current_cost
        stat['revenue'] = Decimal(str(stat['revenue']))
        stat['profit'] = stat['revenue'] - stat['cost']
        
        if stat['revenue'] > Decimal('0'):
            stat['margin'] = (stat['profit'] / stat['revenue']) * Decimal('100')
        else:
            stat['margin'] = Decimal('0')

    product_stats_list = list(product_stats.values())
    
    # Calculate gross profit accurately based on valid decimal values
    total_sales_revenue = Decimal(str(total_sales_revenue))
    profit = total_sales_revenue - sum((Decimal(str(s['cost'])) for s in product_stats_list), Decimal('0'))

    return render(request, 'otchet/otchet.html', {
        'date_from': date_from,
        'date_to': date_to,
        'postavshiki': Postavshik.objects.all(),
        'optoviki': Optovik.objects.all(),
        'incomes': incomes,
        'sales': sales,
        'total_income_cost': total_income_cost,
        'total_sales_revenue': total_sales_revenue,
        'total_debt': total_debt,
        'total_postavshik_debt': total_postavshik_debt,
        'product_stats': list(product_stats.values()),
        'gross_profit': profit,
        'nav_items': get_nav_items(request.user),
        'active_section': 'otchet',
    })


# ─── АНАЛИТИКА ───────────────────────────────────────────────────────────────

@login_required
def analitika(request):
    if not request.user.is_superuser and not request.user.has_section_access('analitika'):
        from django.http import HttpResponseForbidden
        return render(request, '403.html', status=403)

    from django.db.models import Sum, F
    from datetime import date, timedelta
    from django.utils.timezone import make_aware, localtime, localdate
    from datetime import datetime as dt
    import json

    date_from_str = request.GET.get('date_from')
    date_to_str = request.GET.get('date_to')

    today = date.today()
    if not date_from_str or not date_to_str:
        date_from = today - timedelta(days=29)
        date_to = today
    else:
        try:
            date_from = dt.strptime(date_from_str, '%Y-%m-%d').date()
            date_to = dt.strptime(date_to_str, '%Y-%m-%d').date()
        except ValueError:
            date_from = today - timedelta(days=29)
            date_to = today

    dt_from = make_aware(dt.combine(date_from, dt.min.time()))
    dt_to = make_aware(dt.combine(date_to, dt.max.time()))

    total_revenue = Decimal('0')
    total_expense = Decimal('0')
    total_sales_qty = Decimal('0')

    days_diff = (date_to - date_from).days
    timeline_labels = []
    daily_revenue = {}
    daily_expense = {}
    daily_production = {}

    for i in range(days_diff + 1):
        day = date_from + timedelta(days=i)
        day_str = day.strftime('%Y-%m-%d')
        timeline_labels.append(day_str)
        daily_revenue[day_str] = Decimal('0')
        daily_expense[day_str] = Decimal('0')
        daily_production[day_str] = Decimal('0')

    # ----- SALES -----
    sales = OptovikSale.objects.filter(date__range=(dt_from, dt_to)).select_related('added_by', 'product')
    product_stats = {}
    seller_stats = {}

    for s in sales:
        day_str = localtime(s.date).strftime('%Y-%m-%d')
        amount = s.total_amount()
        if day_str in daily_revenue:
            daily_revenue[day_str] += amount
        total_revenue += amount
        total_sales_qty += s.quantity
        
        # Product grouping
        pid = s.product.name
        if pid not in product_stats:
            product_stats[pid] = {'qty': Decimal('0'), 'revenue': Decimal('0')}
        product_stats[pid]['qty'] += s.quantity
        product_stats[pid]['revenue'] += amount

        # Seller grouping
        seller_name = s.added_by.username if s.added_by else 'Неизвестно'
        if seller_name not in seller_stats:
            seller_stats[seller_name] = {'qty': Decimal('0'), 'revenue': Decimal('0')}
        seller_stats[seller_name]['qty'] += s.quantity
        seller_stats[seller_name]['revenue'] += amount

    # ----- INCOMES (Expenses) -----
    incomes = SyryoIncome.objects.filter(date__range=(dt_from, dt_to))
    for inc in incomes:
        day_str = localtime(inc.date).strftime('%Y-%m-%d')
        cost = inc.total_cost()
        if day_str in daily_expense:
            daily_expense[day_str] += cost
        total_expense += cost

    # ----- PRODUCTION -----
    production_logs = ProductionLog.objects.filter(produced_at__range=(dt_from, dt_to))
    total_production = Decimal('0')
    for log in production_logs:
        day_str = localtime(log.produced_at).strftime('%Y-%m-%d')
        if day_str in daily_production:
            daily_production[day_str] += log.quantity
        total_production += log.quantity

    revenue_data = [float(daily_revenue[day]) for day in timeline_labels]
    expense_data = [float(daily_expense[day]) for day in timeline_labels]
    production_data = [float(daily_production[day]) for day in timeline_labels]
    
    # Products sorting
    sorted_products = sorted(product_stats.items(), key=lambda x: x[1]['revenue'], reverse=True)
    top_n_products = sorted_products[:5]
    other_products = sorted_products[5:]
    top_products_labels = [p[0] for p in top_n_products]
    top_products_data = [float(p[1]['revenue']) for p in top_n_products]
    if other_products:
        other_revenue = sum(p[1]['revenue'] for p in other_products)
        top_products_labels.append('Другие')
        top_products_data.append(float(other_revenue))

    # Seller sorting
    sorted_sellers = sorted(seller_stats.items(), key=lambda x: x[1]['revenue'], reverse=True)

    # ----- SYRYO (RAW MATERIALS) -----
    resources = SyryoResource.objects.all()
    syryo_inventory = []
    low_syryo_warnings = []
    
    for r in resources:
        rem = r.total_remaining_base()
        if rem > 0:
            syryo_inventory.append({'name': r.name, 'qty': float(rem)})
        if rem < 100:
            # check the unit name if exists, defaulting to type mass/vol
            unit_display = 'л' if r.unit_type == 'volume' else 'кг'
            low_syryo_warnings.append({'name': r.name, 'qty': rem, 'unit': unit_display})
            
    # Sort inventory for chart
    syryo_inventory.sort(key=lambda x: x['qty'], reverse=True)
    syryo_labels = [r['name'] for r in syryo_inventory]
    syryo_data_values = [r['qty'] for r in syryo_inventory]

    # ----- DEBT ALERTS -----
    overdue_debts = []
    
    # 1. Postavshik Debts
    postavshiki = Postavshik.objects.all()
    for p in postavshiki:
        if p.total_debt() > 0 and p.debt_days() > 10:
            overdue_debts.append({
                'type': 'Поставщик',
                'name': p.name,
                'debt': p.total_debt(),
                'days': p.debt_days()
            })

    # 2. Optovik Debts
    optoviki = Optovik.objects.all()
    for o in optoviki:
        debt = o.total_debt()
        if debt > 0:
            sales_ordered = o.sales.order_by('date')
            total_paid = o.total_paid()
            accumulated = Decimal('0')
            debt_start_date = None
            for osale in sales_ordered:
                osale_cost = osale.total_amount()
                accumulated += osale_cost
                if accumulated > total_paid:
                    debt_start_date = osale.date
                    break
            
            if debt_start_date:
                days_overdue = (today - localdate(debt_start_date)).days
                if days_overdue > 10:
                    overdue_debts.append({
                        'type': 'Оптовик',
                        'name': o.name,
                        'debt': debt,
                        'days': days_overdue
                    })

    context = {
        'date_from': date_from,
        'date_to': date_to,
        'total_revenue': total_revenue,
        'total_expense': total_expense,
        'profit': total_revenue - total_expense,
        'total_sales_qty': total_sales_qty,
        'total_production': total_production,
        
        'timeline_labels_json': json.dumps([dt.strptime(d, "%Y-%m-%d").strftime("%d.%m") for d in timeline_labels]),
        'revenue_data_json': json.dumps(revenue_data),
        'expense_data_json': json.dumps(expense_data),
        'production_data_json': json.dumps(production_data),
        
        'top_products_labels_json': json.dumps(top_products_labels),
        'top_products_data_json': json.dumps(top_products_data),
        'top_products_list': sorted_products,
        
        'syryo_labels_json': json.dumps(syryo_labels),
        'syryo_data_json': json.dumps(syryo_data_values),
        
        'sorted_sellers': sorted_sellers,
        
        'low_syryo_warnings': low_syryo_warnings,
        'overdue_debts': overdue_debts,
        
        'nav_items': get_nav_items(request.user),
        'active_section': 'analitika',
    }
    
    return render(request, 'analitika/analitika.html', context)


# ─── РОЛИ ────────────────────────────────────────────────────────────────────

@login_required
def roli(request):
    roles = Role.objects.all()

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_role':
            name = request.POST.get('name', '').strip()
            permissions = request.POST.getlist('permissions')
            if not name:
                messages.error(request, 'Введите название роли.')
            else:
                role, created = Role.objects.get_or_create(name=name)
                role.permissions = [p for p in permissions if p in SECTION_KEYS]
                role.save()
                messages.success(request, f'Роль "{name}" {"создана" if created else "обновлена"}.')
        elif action == 'delete_role':
            rid = request.POST.get('role_id')
            Role.objects.filter(pk=rid).delete()
            messages.success(request, 'Роль удалена.')
        elif action == 'edit_role':
            rid = request.POST.get('role_id')
            name = request.POST.get('name', '').strip()
            permissions = request.POST.getlist('permissions')
            role = get_object_or_404(Role, pk=rid)
            role.name = name
            role.permissions = [p for p in permissions if p in SECTION_KEYS]
            role.save()
            messages.success(request, f'Роль "{name}" обновлена.')
        return redirect('roli')

    return render(request, 'roli/roli.html', {
        'roles': roles,
        'section_choices': SECTION_CHOICES,
        'nav_items': get_nav_items(request.user),
        'active_section': 'roli',
    })


# ─── ПОЛЬЗОВАТЕЛИ ────────────────────────────────────────────────────────────

@login_required
def users_list(request):
    if not request.user.is_superuser and not request.user.has_section_access('users'):
        from django.http import HttpResponseForbidden
        return render(request, '403.html', status=403)

    users = CustomUser.objects.select_related('role').order_by('username')
    roles = Role.objects.all()

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_user':
            username = request.POST.get('username', '').strip()
            password = request.POST.get('password', '').strip()
            phone = request.POST.get('phone', '').strip()
            role_id = request.POST.get('role_id') or None

            if not username or not password:
                messages.error(request, 'Введите логин и пароль.')
            elif CustomUser.objects.filter(username=username).exists():
                messages.error(request, f'Пользователь "{username}" уже существует.')
            else:
                role = Role.objects.get(pk=role_id) if role_id else None
                user = CustomUser.objects.create_user(username=username, password=password, phone=phone, role=role)
                messages.success(request, f'Пользователь "{username}" создан.')

        elif action == 'edit_user':
            uid = request.POST.get('user_id')
            username = request.POST.get('username', '').strip()
            phone = request.POST.get('phone', '').strip()
            role_id = request.POST.get('role_id') or None
            password = request.POST.get('password', '').strip()
            user = get_object_or_404(CustomUser, pk=uid)
            
            if username and username != user.username:
                if CustomUser.objects.filter(username=username).exists():
                    messages.error(request, f'Логин "{username}" уже занят.')
                else:
                    user.username = username

            user.phone = phone
            user.role = Role.objects.get(pk=role_id) if role_id else None
            if password:
                user.set_password(password)
            user.save()
            messages.success(request, f'Пользователь "{user.username}" обновлён.')

        elif action == 'delete_user':
            uid = request.POST.get('user_id')
            u = get_object_or_404(CustomUser, pk=uid)
            if u == request.user:
                messages.error(request, 'Нельзя удалить самого себя.')
            else:
                u.delete()
                messages.success(request, 'Пользователь удалён.')
        return redirect('users')

    return render(request, 'users/users.html', {
        'users': users,
        'roles': roles,
        'nav_items': get_nav_items(request.user),
        'active_section': 'users',
    })
