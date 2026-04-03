import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

import datetime
from django.utils import timezone
from core.models import ProductionLog

today = timezone.localdate()
dt_from = timezone.make_aware(datetime.datetime.combine(today, datetime.time.min))
dt_to = timezone.make_aware(datetime.datetime.combine(today, datetime.time.max))

logs = ProductionLog.objects.filter(produced_at__range=(dt_from, dt_to)).order_by('product', 'produced_at')
merged = {}
for l in logs:
    merged.setdefault(l.product_id, []).append(l)

for k, v in merged.items():
    if len(v) > 1:
        total = sum(x.quantity for x in v)
        last_log = v[-1]
        last_log.quantity = total
        last_log.save()
        for x in v[:-1]:
            x.delete()
        print(f"Merged {len(v)} logs for product {k} into 1")
