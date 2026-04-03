from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    # Приход
    path('prikhod/', views.prikhod, name='prikhod'),
    # Склад сырьё
    path('sklad-syryo/', views.sklad_syryo, name='sklad_syryo'),
    path('sklad-syryo/detail/<int:resource_id>/', views.sklad_syryo_detail, name='sklad_syryo_detail'),
    # Продукты
    path('produkty/', views.produkty, name='produkty'),
    # Производство
    path('proizvodstvo/', views.proizvodstvo, name='proizvodstvo'),
    # Готовый склад
    path('gotovyy-sklad/', views.gotovyy_sklad, name='gotovyy_sklad'),
    path('gotovyy-sklad/log/', views.gotovyy_sklad_log, name='gotovyy_sklad_log'),
    # Оптовики
    path('optoviki/', views.optoviki, name='optoviki'),
    path('optoviki/detail/<int:optovik_id>/', views.optovik_detail, name='optovik_detail'),
    # Поставщики
    path('postavshiki/', views.postavshiki, name='postavshiki'),
    path('postavshiki/detail/<int:postavshik_id>/', views.postavshik_detail, name='postavshik_detail'),
    # Сотрудники
    path('sotrudniki/', views.sotrudniki, name='sotrudniki'),
    # Отчёт
    path('otchet/', views.otchet, name='otchet'),
    # Аналитика
    path('analitika/', views.analitika, name='analitika'),
    # Роли
    path('roli/', views.roli, name='roli'),
    # Пользователи
    path('users/', views.users_list, name='users'),
]
