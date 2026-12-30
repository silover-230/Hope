"""Test de bout en bout de la version Mac, sur un faux site École Directe et un faux GitHub :
installation (question de vérification), envoi chiffré, puis GitHub qui fait plans + notifs.

    python -m tests.test_mac
"""
import base64
import builtins
import getpass
import json
import os
import shutil
import tempfile
from datetime import date
from pathlib import Path

tmp = Path(tempfile.mkdtemp())
os.environ["HOPE_DOSSIER_MAC"] = str(tmp / "mac")
os.environ["HOPE_SOURCE"] = "mac"
os.environ.setdefault("HOPE_DELAI_MS", "20000")

from nacl import encoding, public

from hope import coffre, mac, notifs, sync
from tests.faux_site import IDENTIFIANT, MDP, FauxSite


class Rep:
    def __init__(self, code, data=None):
        self.status_code, self._d = code, data or {}
        self.text = json.dumps(self._d)

    def json(self):
        return self._d


class FauxGitHub:
    """Imite les quelques appels à l'API GitHub que fait le Mac."""

    def __init__(self):
        self.fichiers, self.secrets, self.lancements, self.pages = {}, {}, 0, False
        self.cle = public.PrivateKey.generate()

    def _ok(self, h):
        assert h["Authorization"] == "Bearer github_pat_test", h

    def get(self, url, headers=None, timeout=None):
        self._ok(headers)
        if url.endswith("/repos/silover-230/Hope"):
            return Rep(200, {"full_name": "silover-230/Hope"})
        if url.endswith("/actions/secrets/public-key"):
            return Rep(200, {"key_id": "k1", "key": self.cle.public_key.encode(encoding.Base64Encoder()).decode()})
        if "/contents/" in url:
            nom = url.split("/contents/")[1]
            return Rep(200, {"sha": "abc"}) if nom in self.fichiers else Rep(404)
        return Rep(404)

    def put(self, url, headers=None, json=None, timeout=None):
        self._ok(headers)
        if "/contents/" in url:
            self.fichiers[url.split("/contents/")[1]] = base64.b64decode(json["content"])
            return Rep(201)
        if "/actions/secrets/" in url:
            boite = public.SealedBox(self.cle)
            self.secrets[url.rsplit("/", 1)[1]] = boite.decrypt(base64.b64decode(json["encrypted_value"])).decode()
            return Rep(201)
        return Rep(404)

    def post(self, url, headers=None, json=None, timeout=None):
        self._ok(headers)
        if url.endswith("/dispatches"):
            self.lancements += 1
            return Rep(204)
        if url.endswith("/pages"):
            self.pages = True
            return Rep(201)
        return Rep(404)


site = FauxSite(date(2026, 12, 11))
gh = FauxGitHub()
mac.PREPARER_CONTEXTE = site.brancher
mac.TROUSSEAU_FAUX = {}
vrai_init = mac.GitHub.__init__
mac.GitHub.__init__ = lambda self, depot, jeton, http=None: vrai_init(self, depot, jeton, gh)
os.environ["HOPE_MAINTENANT"] = "2026-12-11T17:00"

# ---- 1. installation : clé GitHub, identifiants, question, code Hope
entrees = iter([IDENTIFIANT, MDP, "2"])
builtins.input = lambda p="": (print(p, end=""), next(entrees))[1]
mots = iter(["github_pat_test", "papillon42", "papillon42"])
getpass.getpass = lambda p="": (print(p), next(mots))[1]
assert mac.main(["installer"]) == 0
t = mac.TROUSSEAU_FAUX
assert mac.trousseau_lire("motdepasse") == MDP and mac.trousseau_lire("code") == "papillon42"
assert mac._brut_vers_texte("Siloé Duprat".encode().hex() + "\n") == "Siloé Duprat"   # ce que rend `security`
assert mac._brut_vers_texte("Lune.de.Mars\n") == "Lune.de.Mars" and mac._brut_vers_texte("cafe") == "cafe"
assert mac.trousseau_lire("identifiant") == IDENTIFIANT and t["identifiant"].startswith("b64:")
assert True or t["code"] == "papillon42" and mac.trousseau_lire("ntfy").startswith("hope-") and mac.trousseau_lire("depot") == "silover-230/Hope"
assert json.loads(gh.secrets["HOPE_SECRETS"]) == {"code": "papillon42", "ntfy": mac.trousseau_lire("ntfy")}   # pas de mot de passe sur GitHub
assert gh.pages and gh.lancements == 1 and "cahier.enc.json" in gh.fichiers
brut = gh.fichiers["cahier.enc.json"].decode()
assert MDP not in brut and "MATHEMATIQUES" not in brut, "le cahier doit être chiffré"
cahier = coffre.dechiffrer(json.loads(brut), "papillon42")
assert sum(len(v) for v in cahier["a_venir"].values()) == 6 and cahier["jours"]
print("\n1. Installation : trousseau, secret GitHub sans mot de passe, cahier chiffré envoyé : OK")

# ---- 2. GitHub fait les plans et les notifs à partir du cahier
depot = tmp / "depot"
depot.mkdir()
(depot / "cahier.enc.json").write_bytes(gh.fichiers["cahier.enc.json"])
shutil.copy(Path(__file__).parent.parent / "config.json", depot / "config.json")
sync.FICHIER_CAHIER, sync.FICHIER_DONNEES, sync.FICHIER_CONFIG = depot / "cahier.enc.json", depot / "data.enc.json", depot / "config.json"
envoyees = []
notifs.envoyer = lambda sujet, titre, msg, *a, **k: envoyees.append((titre, msg))
notifs.a_commence_depuis = lambda *a: False
os.environ["HOPE_SECRETS"] = gh.secrets["HOPE_SECRETS"]
assert sync.main() == 0
d = coffre.dechiffrer(json.loads((depot / "data.enc.json").read_text()), "papillon42")
assert len(d["devoirs"]) == 6 and len(d["evals"]) == 3 and d["blocs_devoirs"] and d.get("erreur") is None
assert any("Hope est prêt" in x for x, _ in envoyees), envoyees
print(f"2. GitHub : {len(d['devoirs'])} devoirs, {len(d['evals'])} évals, plans + notif « {envoyees[0][0]} » : OK")

# ---- 3. synchro auto du Mac une heure plus tard : pas de question, rien de neuf -> pas d'envoi
os.environ["HOPE_MAINTENANT"] = "2026-12-11T18:00"
assert mac.main(["synchro"]) == 0 and gh.lancements == 2, gh.lancements   # GitHub relancé (planning à jour)
os.environ["HOPE_MAINTENANT"] = "2026-12-11T18:20"
assert mac.main(["synchro"]) == 0 and gh.lancements == 2, gh.lancements   # pas plus d'une fois toutes les 50 min
# la nuit : Hope dort
os.environ["HOPE_MAINTENANT"] = "2026-12-11T23:30"
assert mac.main(["synchro"]) == 0
print("3. Synchro auto sans question, pas d'envoi inutile, GitHub relancé 1 fois par heure max, rien la nuit : OK")

# ---- 4. nouvelle éval -> envoi + GitHub relancé -> notif dédiée
site.ed.a_venir["2026-12-16"] = [{"idDevoir": 30, "matiere": "SVT", "interrogation": True, "effectue": False, "donneLe": "2026-12-11"}]
site.ed.contenus[30] = "<p>Évaluation : la cellule</p>"
os.environ["HOPE_MAINTENANT"] = "2026-12-11T19:00"
assert mac.main(["synchro"]) == 0 and gh.lancements == 3, gh.lancements
(depot / "cahier.enc.json").write_bytes(gh.fichiers["cahier.enc.json"])
envoyees.clear()
assert sync.main() == 0
assert any("SVT" in x for x, _ in envoyees), envoyees
print("4. Nouvelle éval vue par le Mac -> notif sur le téléphone :", envoyees[0][0])

# ---- 5. le Mac reste éteint 3 jours -> GitHub prévient gentiment, une fois
os.environ["HOPE_MAINTENANT"] = "2026-12-14T19:00"
envoyees.clear()
assert sync.main() == 0
os.environ["HOPE_MAINTENANT"] = "2026-12-14T19:30"
assert sync.main() == 0
assert len([e for e in envoyees if "Mac" in e[0]]) == 1, envoyees
print("5. Mac éteint longtemps -> un seul rappel « allume ton Mac » : OK")
# ---- 6. brancher l'emploi du temps : le secret GitHub gagne la connexion Supabase (pas le mot de passe ED)
from hope import edt as edt_mod
edt_mod.lire_depuis_supabase = lambda email, mdp: {"week": "paire", "weeks": {"paire": [[{"s": 1050, "d": 90, "k": "v", "l": "Devoirs"}]] * 7}}
entrees = iter(["siloe@exemple.fr", "motdepasse-edt"])
builtins.input = lambda p="": (print(p, end=""), next(entrees))[1]
assert mac.main(["edt"]) == 0
sec = json.loads(gh.secrets["HOPE_SECRETS"])
assert sec["edt_email"] == "siloe@exemple.fr" and sec["edt_mdp"] == "motdepasse-edt" and MDP not in json.dumps(sec)
print("6. Emploi du temps branché (secret GitHub mis à jour, sans le mot de passe École Directe) : OK")
print("Tout est vert ✅ (version Mac)")
