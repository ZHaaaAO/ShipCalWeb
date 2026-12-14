import re

with open('BottomSlamming/frontend/index.html', encoding='utf-8') as f:
    html = f.read()

tabs = ['pressure', 'plating', 'stiffener', 'psm']

for tab in tabs:
    m = re.search(rf'<section[^>]*id="tab-{tab}"[^>]*>([\s\S]*?)</section>', html)
    if not m:
        # maybe div
        m = re.search(rf'<div[^>]*id="tab-{tab}"[^>]*>([\s\S]*?)</div>\s*<!--\s*tab', html)
    if m:
        content = m.group(1)
        inputs = re.findall(r'<(?:input|select)[^>]+id="([^"]+)"[^>]*>', content)
        print(f'=== tab-{tab} ===')
        for inp in inputs:
            key = re.sub(r'^[a-z]+-', '', inp)
            print(f'  raw id: {inp:<25} -> parsed key: {key}')
    else:
        print(f'=== tab-{tab} NOT FOUND ===')

