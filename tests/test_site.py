"""Vérifie que le JavaScript du site n'a pas d'erreur de syntaxe (une seule suffit à bloquer tout Hope).

À lancer avant chaque envoi : python3 -m tests.test_site
"""
import re
import subprocess
import tempfile
from pathlib import Path

racine = Path(__file__).parent.parent
html = (racine / "index.html").read_text(encoding="utf-8")
scripts = re.findall(r"<script>(.*?)</script>", html, flags=re.S)
assert scripts, "aucun script trouvé dans index.html"
fichiers = []
for i, code in enumerate(scripts):
    f = Path(tempfile.mkdtemp()) / f"script{i}.js"
    f.write_text(code, encoding="utf-8")
    fichiers.append(f)
fichiers.append(racine / "emploi.js")
for f in fichiers:
    r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, f"Erreur de syntaxe dans {f.name} :\n{r.stderr}"
print(f"Tout est vert ✅ (site : {len(fichiers)} scripts sans erreur de syntaxe)")
