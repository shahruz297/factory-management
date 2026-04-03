import os
import re

src = 'templates/optoviki/optoviki.html'
dest_dir = 'templates/postavshiki'
dest = 'templates/postavshiki/postavshiki.html'

if not os.path.exists(dest_dir):
    os.makedirs(dest_dir)

with open(src, 'r', encoding='utf-8') as f:
    content = f.read()

# Replacements
content = content.replace('Оптовики', 'Поставщики сырья')
content = content.replace('Оптовик', 'Поставщик')
content = content.replace('оптовик', 'поставщик')
content = content.replace('optoviki', 'postavshiki')
content = content.replace('optovik', 'postavshik')
content = content.replace('OPTOVIKI', 'POSTAVSHIKI')
content = content.replace('Optovik', 'Postavshik')

# Specific adjustments
content = content.replace('add_sale', 'add_price')

with open(dest, 'w', encoding='utf-8') as f:
    f.write(content)

print("Done copying and replacing")
