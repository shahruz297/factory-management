"""
FIFO service: deduct raw materials from SyryoIncome batches oldest-first.
"""
from decimal import Decimal
from .models import SyryoIncome


def fifo_deduct(resource, amount_base):
    """
    Deduct `amount_base` base units from the FIFO queue of SyryoIncome for `resource`.
    Returns list of (income, deducted_amount) tuples, or raises ValueError if insufficient stock.
    """
    batches = SyryoIncome.objects.filter(
        resource=resource,
        remaining_base__gt=0
    ).order_by('date')

    total_available = sum(b.remaining_base for b in batches)
    if total_available < amount_base:
        return None, f"Недостаточно сырья. Нужно: {amount_base}, доступно: {total_available}"

    amount_base = Decimal(str(amount_base))
    deductions = []
    remaining_to_deduct = amount_base

    for batch in batches:
        if remaining_to_deduct <= 0:
            break
        deduct = min(batch.remaining_base, remaining_to_deduct)
        batch.remaining_base -= deduct
        batch.save(update_fields=['remaining_base'])
        deductions.append((batch, deduct))
        remaining_to_deduct -= deduct

    return deductions, None


def calculate_cost_fifo_preview(resource, amount_base):
    """
    Calculate total cost for `amount_base` units using FIFO pricing (without deducting).
    Returns (total_cost, error_message).
    """
    batches = SyryoIncome.objects.filter(
        resource=resource,
        remaining_base__gt=0
    ).order_by('date')

    total_available = sum(b.remaining_base for b in batches)
    if total_available < Decimal(str(amount_base)):
        return Decimal('0'), "Недостаточно сырья"

    amount_needed = Decimal(str(amount_base))
    total_cost = Decimal('0')

    for batch in batches:
        if amount_needed <= 0:
            break
        take = min(batch.remaining_base, amount_needed)
        total_cost += take * batch.price_per_base
        amount_needed -= take

    return total_cost, None


def produce_product(product, quantity, user):
    """
    Produce `quantity` units of `product`:
    - Deduct required raw materials (FIFO) for each recipe item
    - Add to GotovyyTovar stock
    - Create ProductionLog
    Returns (success, error_message).
    """
    from .models import GotovyyTovar, ProductionLog

    recipe_items = product.recipe_items.select_related('resource').all()
    if not recipe_items.exists():
        # No recipe — just produce
        pass

    # First pass: check all materials available
    for item in recipe_items:
        needed_base = (item.quantity_base / product.yield_amount) * quantity
        batches = SyryoIncome.objects.filter(
            resource=item.resource,
            remaining_base__gt=0
        ).order_by('date')
        available = sum(b.remaining_base for b in batches)
        if available < needed_base:
            return False, f"Нехватка сырья: {item.resource.name}. Нужно: {needed_base}, есть: {available}"

    # Second pass: actually deduct
    for item in recipe_items:
        needed_base = (item.quantity_base / product.yield_amount) * quantity
        _, err = fifo_deduct(item.resource, needed_base)
        if err:
            return False, err

    # Update stock
    stock, _ = GotovyyTovar.objects.get_or_create(product=product)
    stock.quantity += quantity
    stock.save()

    # Log - Aggregate by day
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
        log.quantity += quantity
        log.produced_at = timezone.now()
        log.produced_by = user
        log.save()
    else:
        ProductionLog.objects.create(product=product, quantity=quantity, produced_by=user)

    return True, None
