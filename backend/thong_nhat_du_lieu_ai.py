from pathlib import Path
from datetime import datetime
import shutil
import re

path = Path("frontend/src/DashboardAI.jsx")

source = path.read_text(encoding="utf-8-sig")

old = "const [aiMode, setAiMode] = useState('real')"

if old not in source:
    raise SystemExit("AI mode state not found")

source = source.replace(
    old,
    "const aiMode = 'demo'",
    1
)

pattern = (
    r'<h3 style=\{\{ marginTop: 0 \}\}>'
    r'[^<]*</h3>\s*'
    r'<div style=\{\{ display: \'flex\', gap: 10,'
    r' flexWrap: \'wrap\' \}\}>'
    r'[\s\S]*?</div>\s*'
    r'<p style=\{\{ marginBottom: 0,'
    r' color: \'#475569\' \}\}>'
    r'[\s\S]*?</p>'
)

replacement = r'''
<h3 style={{ marginTop: 0 }}>
    {"D\u1EEF li\u1EC7u hu\u1EA5n luy\u1EC7n AI"}
</h3>

<p style={{ marginBottom: 8, color: '#475569' }}>
    {"S\u1EED d\u1EE5ng to\u00E0n b\u1ED9 ph\u00F2ng tr\u1ECD \u0111\u00E3 duy\u1EC7t v\u00E0 \u0111\u1EE7 \u0111i\u1EC1u ki\u1EC7n ph\u00E2n t\u00EDch."}
</p>

<p style={{ marginBottom: 0, color: '#2563eb', fontWeight: 600 }}>
    {"S\u1ED1 ph\u00F2ng hu\u1EA5n luy\u1EC7n: "}
    {aiRoomCount ?? "..."}
</p>
'''

source, count = re.subn(
    pattern,
    lambda m: replacement,
    source,
    count=1
)

if count != 1:
    raise SystemExit("AI mode panel not found")

pattern_note = (
    r"<p style=\{\{ color: '#64748b' \}\}>"
    r"[^<]*demo[^<]*</p>"
)

source = re.sub(
    pattern_note,
    lambda m: r'''
<p style={{ color: '#64748b' }}>
    {"D\u1EEF li\u1EC7u ph\u00E2n t\u00EDch t\u1EEB c\u00E1c ph\u00F2ng tr\u1ECD \u0111\u1EE7 \u0111i\u1EC1u ki\u1EC7n."}
</p>
''',
    source
)

if "setAiMode" in source:
    raise SystemExit("Unexpected AI mode references remain")

stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

backup = path.with_name(
    f"DashboardAI_{stamp}.jsx.bak"
)

shutil.copy2(path, backup)

path.write_text(
    source,
    encoding="utf-8"
)

print("BACKUP:", backup)
print("AI MODE BUTTONS REMOVED")
print("ALL DATA MODE ENABLED")
print("DASHBOARD UPDATED")
