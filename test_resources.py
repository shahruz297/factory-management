import os, django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()
from core.models import SyryoResource
print([r.name for r in SyryoResource.objects.all()])
