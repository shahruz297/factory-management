import os
import django
from decimal import Decimal
from django.db.models import Sum, F

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "biznes_project.settings")
django.setup()

from core.models import OptovikSale, SyryoIncome, Product

sales = OptovikSale.objects.all().select_related("product")
print("Total sales count:", sales.count())
product_stats = {}
for sale in sales:
    pid = sale.product.id
    if pid not in product_stats:
        product_stats[pid] = {"name": sale.product.name, "qty": 0, "revenue": Decimal("0"), "cost": Decimal("0")}
    product_stats[pid]["qty"] += sale.quantity
    product_stats[pid]["revenue"] += sale.total_amount()

for pid, stat in product_stats.items():
    try:
        product = Product.objects.get(pk=pid)
        for item in product.recipe_items.all():
            avg = SyryoIncome.objects.filter(resource=item.resource).aggregate(
                total_base=Sum("quantity_base"),
                total_cost=Sum(F("quantity_base") * F("price_per_base"))
            )
            if avg["total_base"] and avg["total_base"] > 0:
                avg_price = avg["total_cost"] / avg["total_base"]
                stat["cost"] += avg_price * item.quantity_base * stat["qty"]
    except Product.DoesNotExist:
        pass
    stat["profit"] = stat["revenue"] - stat["cost"]
    print("Stat:", stat["name"], "- Revenue:", stat["revenue"], "Cost:", stat["cost"], "Profit:", stat["profit"])

gross_profit = sum(s["revenue"] for s in product_stats.values()) - sum(s["cost"] for s in product_stats.values())
print("Gross Profit:", gross_profit)
