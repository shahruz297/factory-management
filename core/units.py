from decimal import Decimal

# Unit conversion system
# Mass: base unit = gram (g)
# Volume: base unit = milliliter (ml)

MASS_UNITS = {
    'мг': Decimal('0.001'),
    'г': Decimal('1'),
    'кг': Decimal('1000'),
    'т': Decimal('1000000'),
}

VOLUME_UNITS = {
    'мл': Decimal('1'),
    'л': Decimal('1000'),
}

ALL_UNITS = {**MASS_UNITS, **VOLUME_UNITS}

UNIT_TYPE = {
    'мг': 'mass', 'г': 'mass', 'кг': 'mass', 'т': 'mass',
    'мл': 'volume', 'л': 'volume',
}

MASS_UNIT_CHOICES = [('мг', 'мг'), ('г', 'г'), ('кг', 'кг'), ('т', 'т')]
VOLUME_UNIT_CHOICES = [('мл', 'мл'), ('л', 'л')]
ALL_UNIT_CHOICES = MASS_UNIT_CHOICES + VOLUME_UNIT_CHOICES

BASE_UNIT_LABEL = {'mass': 'г', 'volume': 'мл'}


def to_base(quantity, unit):
    """Convert quantity in given unit to base unit (g or ml)."""
    factor = ALL_UNITS.get(unit, Decimal('1'))
    return Decimal(str(quantity)) * factor


def format_mass(grams):
    """Format grams as human-readable: '1 т 500 кг 290 г 500 мг'"""
    if grams is None:
        return '0 г'
    grams = Decimal(str(grams))
    if grams < 0:
        return '0 г'

    parts = []
    total_mg = int(grams * 1000)

    t = total_mg // (1000 * 1000 * 1000)
    total_mg %= (1000 * 1000 * 1000)
    kg = total_mg // (1000 * 1000)
    total_mg %= (1000 * 1000)
    g = total_mg // 1000
    mg = total_mg % 1000

    if t > 0:
        parts.append(f'{t} т')
    if kg > 0:
        parts.append(f'{kg} кг')
    if g > 0:
        parts.append(f'{g} г')
    if mg > 0:
        parts.append(f'{mg} мг')

    return ' '.join(parts) if parts else '0 г'


def format_volume(ml):
    """Format ml as human-readable: '1 л 500 мл'"""
    if ml is None:
        return '0 мл'
    ml = Decimal(str(ml))
    if ml < 0:
        return '0 мл'

    l_int = int(ml) // 1000
    ml_int = int(ml) % 1000

    parts = []
    if l_int > 0:
        parts.append(f'{l_int} л')
    if ml_int > 0:
        parts.append(f'{ml_int} мл')

    return ' '.join(parts) if parts else '0 мл'


def format_quantity(base_value, unit_type):
    """Auto-format based on unit type."""
    if unit_type == 'mass':
        return format_mass(base_value)
    elif unit_type == 'volume':
        return format_volume(base_value)
    return str(base_value)


def get_unit_type(unit):
    return UNIT_TYPE.get(unit, 'mass')
