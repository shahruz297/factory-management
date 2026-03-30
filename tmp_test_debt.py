import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()
from core.models import Optovik, OptovikDebtPayment
for o in Optovik.objects.all():
    print(f"Optovik: {o.name}")
    print(f"  Sales Amount: {o.total_sales_amount()}")
    print(f"  Sales Paid: {o.total_paid()}")
    
    total_amount = o.total_sales_amount()
    total_paid = o.total_paid()
    total_debt_payments = sum(dp.amount for dp in o.debt_payments.all())
    print(f"  Debt Payments: {total_debt_payments}")
    print(f"  Calculated Debt: {o.total_debt()}")
