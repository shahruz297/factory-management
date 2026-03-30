import os
import re

d = r'c:\Users\Admin\Desktop\biznes_project\templates'
emojis = {}
for root, _, files in os.walk(d):
    for f in files:
        if f.endswith('.html'):
            path = os.path.join(root, f)
            with open(path, 'r', encoding='utf-8') as file:
                text = file.read()
                # Find all emojis (roughly)
                matches = re.findall(r'[\U00010000-\U0010ffff]', text)
                
                # Some are not in the upper plane (like ♻️)
                # Let's just catch some basic ones too
                matches += re.findall(r'[\u2600-\u27BF]', text)
                for m in matches:
                    emojis[m] = emojis.get(m, 0) + 1
                    
for k, v in emojis.items():
    print(k, v)
