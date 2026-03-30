from django.contrib import admin
from .models import (
    SyryoResource, SyryoIncome, Product, ProductRecipeItem,
    GotovyyTovar, ProductionLog, Optovik, OptovikSale, OptovikPayment,
    Role, CustomUser
)

admin.site.register(SyryoResource)
admin.site.register(SyryoIncome)
admin.site.register(Product)
admin.site.register(ProductRecipeItem)
admin.site.register(GotovyyTovar)
admin.site.register(ProductionLog)
admin.site.register(Optovik)
admin.site.register(OptovikSale)
admin.site.register(OptovikPayment)
admin.site.register(Role)
admin.site.register(CustomUser)
