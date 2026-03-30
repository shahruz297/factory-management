from django import template
from core.units import format_quantity, get_unit_type

register = template.Library()

@register.filter
def tg(value):
    """Format as tenge: 15 000 тг"""
    try:
        v = float(value)
        return f"{v:,.0f} тг".replace(',', ' ')
    except (TypeError, ValueError):
        return '—'

@register.filter
def section_label(key):
    labels = {
        'prikhod': 'Приход',
        'sklad_syryo': 'Сырьевые ресурсы',
        'gotovyy_sklad': 'Готовый склад',
        'optoviki': 'Оптовики',
        'sotrudniki': 'Сотрудники',
        'otchet': 'Отчёт',
        'produkty': 'Продукты',
        'roli': 'Роли',
        'users': 'Пользователи',
    }
    return labels.get(key, key)

@register.filter
def has_permission(user, section):
    return user.has_section_access(section)

@register.simple_tag
def format_qty(base_value, unit_type):
    return format_quantity(base_value, unit_type)
