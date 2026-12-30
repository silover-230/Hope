"""Si École Directe renomme ou change son bouton de connexion, Hope doit quand même se connecter.

    python -m tests.test_bouton
"""
import builtins
import getpass
import os
import tempfile
from datetime import date
from pathlib import Path

os.environ["HOPE_SOURCE"] = "ed"
os.environ["HOPE_MODE"] = "navigateur"
os.environ.setdefault("HOPE_DELAI_MS", "20000")

import premiere_connexion as pc
from tests import faux_site
from tests.faux_site import IDENTIFIANT, MDP, FauxSite

ORIGINAL = faux_site.PAGE_LOGIN
assert '>Connexion</button>' in ORIGINAL
variantes = {
    "bouton renommé « Se connecter »": ORIGINAL.replace('>Connexion</button>', '>Se connecter</button>'),
    "bouton sans texte (juste une flèche)": ORIGINAL.replace('>Connexion</button>', ' aria-label=""><span>→</span></button>'),
}
for nom, page in variantes.items():
    faux_site.PAGE_LOGIN = page
    site = FauxSite(date(2026, 12, 11))
    tmp = Path(tempfile.mkdtemp())
    pc.DONNEES, pc.CAPTURE, pc.ENVOYER, pc.PREPARER_CONTEXTE = tmp / "data.enc.json", tmp / "echec.png", False, site.brancher
    entrees = iter([IDENTIFIANT, MDP, "2", ""])
    builtins.input = lambda p="": (print(p, end=""), next(entrees))[1]
    codes = iter(["papillon42", "papillon42"])
    getpass.getpass = lambda p="": (print(p), next(codes))[1]
    assert pc.main() == 0, nom
    print(f"\n✔ {nom} : connexion OK")
# pire cas : plus de bouton du tout -> message clair avec ce que Hope voit (pour qu'on corrige vite)
import re as _re
faux_site.PAGE_LOGIN = _re.sub(r'<button type="submit" id="go">Connexion</button>', '<a class="btn" href="#">Aide</a>', ORIGINAL)
site = FauxSite(date(2026, 12, 11))
from hope.ed_navigateur import EcoleDirecteNavigateur
from hope.ed_client import EDError
nav = EcoleDirecteNavigateur(IDENTIFIANT); nav.preparer_contexte = site.brancher
try:
    with nav:
        nav.login(MDP)
    raise AssertionError("aurait dû échouer")
except EDError as e:
    msg = str(e)
    assert "a changé" in msg and "Aide" in msg and MDP not in msg, msg
    print("✔ plus de bouton : message clair →", msg)
faux_site.PAGE_LOGIN = ORIGINAL
print("Tout est vert ✅ (bouton de connexion changé)")
