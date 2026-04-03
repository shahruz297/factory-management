import os, django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()
from core.models import Postavshik
for p in Postavshik.objects.all():
    try:
        print(p.name, p.debt_days())
    except Exception as e:
        print(f"Error for {p.name}: {e}")
