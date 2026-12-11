"""Test complet en mode « vrai navigateur », sur un faux site École Directe :
première connexion (avec question), puis synchro automatique SANS question.

    python -m tests.test_navigateur
(Chromium doit être installé : python -m playwright install chromium)
"""
import builtins
import getpass
import json
import os
import shutil
import tempfile
from datetime import date
from pathlib import Path

os.environ["HOPE_SOURCE"] = "ed"
os.environ["HOPE_MODE"] = "navigateur"
os.environ.setdefault("HOPE_DELAI_MS", "20000")

import premiere_connexion as pc
from hope import coffre, notifs, sync
from tests.faux_site import IDENTIFIANT, MDP, FauxSite

site = FauxSite(date(2026, 12, 11))
tmp = Path(tempfile.mkdtemp())

# ---- 1. première connexion : mauvais mot de passe -> refus propre, rien d'écrit
pc.DONNEES, pc.CAPTURE, pc.ENVOYER, pc.PREPARER_CONTEXTE = tmp / "data.enc.json", tmp / "echec.png", False, site.brancher
entrees = iter([IDENTIFIANT, "mauvais"])
builtins.input = lambda p="": (print(p, end=""), next(entrees))[1]
assert pc.main() == 1 and not pc.DONNEES.exists()
print("\n1. Mauvais mot de passe refusé proprement : OK")

# ---- 2. première connexion : bon mot de passe + question + code Hope
entrees = iter([IDENTIFIANT, MDP, "2", ""])
builtins.input = lambda p="": (print(p, end=""), next(entrees))[1]
codes = iter(["papillon42", "papillon42"])
getpass.getpass = lambda p="": (print(p), next(codes))[1]
assert pc.main() == 0
d = coffre.dechiffrer(json.loads(pc.DONNEES.read_text()), "papillon42")
fa = [o for o in d["navigateur"]["origins"] if "ecoledirecte" in o["origin"]][0]["localStorage"]
assert "CN-ok" in json.dumps(fa), fa
print("2. Première connexion + question + appareil mémorisé (chiffré) : OK")

# ---- 3. synchro automatique avec l'état gardé : pas de question, cahier de texte lu
envoyees = []
notifs.envoyer = lambda sujet, titre, msg, *a, **k: envoyees.append((titre, msg))
notifs.a_commence_depuis = lambda *a: False
sync.FICHIER_DONNEES = pc.DONNEES
shutil.copy(Path(__file__).parent.parent / "config.json", tmp / "config.json")
sync.FICHIER_CONFIG = tmp / "config.json"
sync.PREPARER_CONTEXTE = site.brancher
os.environ["HOPE_SECRETS"] = json.dumps({"identifiant": IDENTIFIANT, "motdepasse": MDP, "code": "papillon42", "ntfy": "hope-test"})
os.environ["HOPE_MAINTENANT"] = "2026-12-11T17:00"
os.environ["HOPE_FORCER"] = "1"
assert sync.main() == 0
d = coffre.dechiffrer(json.loads(pc.DONNEES.read_text()), "papillon42")
assert d.get("erreur") is None and len(d["devoirs"]) == 6 and d["evals"], d.get("erreur")
assert any("Hope est prêt" in t for t, _ in envoyees), envoyees
print(f"3. Synchro auto sans question : {len(d['devoirs'])} devoirs, {len(d['evals'])} évals, notif « {envoyees[-1][0]} » : OK")

# ---- 4. sans l'appareil mémorisé -> la synchro signale qu'il faut refaire la première connexion
d.pop("navigateur")
pc.DONNEES.write_text(json.dumps(coffre.chiffrer(d, "papillon42")))
envoyees.clear()
os.environ["HOPE_MAINTENANT"] = "2026-12-11T18:00"
assert sync.main() == 0
d = coffre.dechiffrer(json.loads(pc.DONNEES.read_text()), "papillon42")
assert "question de vérification" in d["erreur"]["message"] and len(d["devoirs"]) == 6
print("4. Appareil oublié -> erreur claire + notif, devoirs gardés : OK")
print("Tout est vert ✅ (mode navigateur)")
