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
    OptovikDebtPayment,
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
        ('gotovyy_sklad', 'Готовый склад', 'icon-gotovyy'),
        ('optoviki', 'Оптовики', 'icon-optoviki'),
        ('sotrudniki', 'Сотрудники', 'icon-sotrudniki'),
        ('otchet', 'Отчёт', 'icon-otchet'),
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
    incomes = SyryoIncome.objects.select_related('resource', 'added_by').order_by('-date')[:100]

    if request.method == 'POST':
        resource_id = request.POST.get('resource_id')
        new_resource_name = request.POST.get('new_resource_name', '').strip()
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

        SyryoIncome.objects.create(
            resource=resource,
            quantity_base=qty_base,
            remaining_base=qty_base,
            price_per_base=price_per_base,
            input_quantity=input_qty,
            input_unit=input_unit,
            input_price_per_unit=input_price,
            added_by=request.user,
        )
        messages.success(request, f'Приход добавлен: {resource.name} {input_qty} {input_unit}')
        return redirect('prikhod')

    return render(request, 'prikhod/prikhod.html', {
        'resources': resources,
        'incomes': incomes,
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
    products = Product.objects.prefetch_related('recipe_items__resource').all()
    resources = SyryoResource.objects.all()

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_product':
            name = request.POST.get('name', '').strip()
            if not name:
                messages.error(request, 'Введите название продукта.')
                return redirect('produkty')
            product, created = Product.objects.get_or_create(name=name)
            if not created:
                messages.warning(request, f'Продукт "{name}" уже существует.')
            else:
                # Handle recipe items from POST
                resource_ids = request.POST.getlist('recipe_resource[]')
                qtys = request.POST.getlist('recipe_qty[]')
                units = request.POST.getlist('recipe_unit[]')
                for rid, qty, unit in zip(resource_ids, qtys, units):
                    if not rid or not qty:
                        continue
                    try:
                        res = SyryoResource.objects.get(pk=rid)
                        qty_dec = Decimal(qty)
                        qty_base = to_base(qty_dec, unit)
                        ProductRecipeItem.objects.create(
                            product=product,
                            resource=res,
                            quantity_base=qty_base,
                            input_quantity=qty_dec,
                            input_unit=unit,
                        )
                    except Exception:
                        pass
                messages.success(request, f'Продукт "{name}" добавлен.')
        elif action == 'edit_product':
            pid = request.POST.get('product_id')
            name = request.POST.get('name', '').strip()
            if not name:
                messages.error(request, 'Введите название продукта.')
                return redirect('produkty')
            
            product = get_object_or_404(Product, pk=pid)
            product.name = name
            product.save()

            # Clear old recipe items and recreate
            ProductRecipeItem.objects.filter(product=product).delete()
            
            resource_ids = request.POST.getlist('recipe_resource[]')
            qtys = request.POST.getlist('recipe_qty[]')
            units = request.POST.getlist('recipe_unit[]')
            
            for rid, qty, unit in zip(resource_ids, qtys, units):
                if not rid or not qty:
                    continue
                try:
                    res = SyryoResource.objects.get(pk=rid)
                    qty_dec = Decimal(qty)
                    qty_base = to_base(qty_dec, unit)
                    ProductRecipeItem.objects.create(
                        product=product,
                        resource=res,
                        quantity_base=qty_base,
                        input_quantity=qty_dec,
                        input_unit=unit,
                    )
                except Exception:
                    pass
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
    products = Product.objects.prefetch_related('stock', 'recipe_items__resource').all()
    stock_data = []
    for p in products:
        try:
            qty = p.stock.quantity
        except GotovyyTovar.DoesNotExist:
            qty = 0
        stock_data.append({'product': p, 'quantity': qty})

    if request.method == 'POST':
        product_id = request.POST.get('product_id')
        qty_str = request.POST.get('quantity', '').strip()
        try:
            qty = int(qty_str)
            if qty <= 0:
                raise ValueError
        except (ValueError, TypeError):
            messages.error(request, 'Введите корректное количество.')
            return redirect('gotovyy_sklad')

        product = get_object_or_404(Product, pk=product_id)
        success, error = produce_product(product, qty, request.user)
        if success:
            messages.success(request, f'Произведено: {product.name} × {qty} шт.')
        else:
            messages.error(request, f'Ошибка: {error}')
        return redirect('gotovyy_sklad')

    return render(request, 'gotovyy_sklad/gotovyy_sklad.html', {
        'stock_data': stock_data,
        'products': products,
        'nav_items': get_nav_items(request.user),
        'active_section': 'gotovyy_sklad',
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


# ─── ОПТОВИКИ ────────────────────────────────────────────────────────────────

@login_required
def optoviki(request):
    optoviki_list = Optovik.objects.all()
    optovik_data = []
    total_sales_global = Decimal('0')
    total_debt_global = Decimal('0')
    
    for o in optoviki_list:
        sales = o.total_sales_amount()
        debt = o.total_debt()
        total_sales_global += sales
        total_debt_global += debt
        optovik_data.append({
            'optovik': o,
            'total_debt': debt,
            'total_sales': sales,
            'total_paid': o.total_paid(),
            'total_sales_amount': sales,
        })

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

    return render(request, 'optoviki/optoviki.html', {
        'optovik_data': optovik_data,
        'total_sales_global': total_sales_global,
        'total_debt_global': total_debt_global,
        'products': products,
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

    today = date.today()
    try:
        from datetime import datetime
        date_from = datetime.strptime(date_from_str, '%Y-%m-%d').date() if date_from_str else today.replace(day=1)
        date_to = datetime.strptime(date_to_str, '%Y-%m-%d').date() if date_to_str else today
    except ValueError:
        date_from = today.replace(day=1)
        date_to = today

    from django.utils.timezone import make_aware
    from datetime import datetime as dt
    dt_from = make_aware(dt.combine(date_from, dt.min.time()))
    dt_to = make_aware(dt.combine(date_to, dt.max.time()))

    # Приходы
    incomes = SyryoIncome.objects.filter(date__range=(dt_from, dt_to))
    total_income_cost = sum(i.quantity_base * i.price_per_base for i in incomes)

    # Продажи
    sales = OptovikSale.objects.filter(date__range=(dt_from, dt_to)).select_related('product', 'optovik')
    total_sales_revenue = sum(s.total_amount() for s in sales)

    # Долги оптовиков
    all_optoviki = Optovik.objects.all()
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
        'incomes': incomes,
        'sales': sales,
        'total_income_cost': total_income_cost,
        'total_sales_revenue': total_sales_revenue,
        'total_debt': total_debt,
        'product_stats': list(product_stats.values()),
        'gross_profit': profit,
        'nav_items': get_nav_items(request.user),
        'active_section': 'otchet',
    })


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
