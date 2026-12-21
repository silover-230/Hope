"""Tests de Hope avec un faux École Directe : python -m tests.test_hope"""
import json
import os
os.environ["HOPE_SOURCE"] = "ed"
os.environ["HOPE_MODE"] = "api"  # ce test-ci utilise le faux serveur en requêtes directes
import shutil
import tempfile
from datetime import date
from pathlib import Path

from hope import coffre, ed_client, ia, notifs, sync
from tests.faux_ecoledirecte import FauxED, brancher

AUJ = date(2026, 12, 10)  # un jeudi
faux = FauxED(AUJ)
brancher(faux)

# ---- 1. première connexion avec question de vérification
ed = ed_client.EcoleDirecte("siloe.d", "uuid-test")
try:
    ed.login("MonMotDePasse&+é")
    raise SystemExit("la question aurait dû être demandée")
except ed_client.QuestionDeSecuriteDemandee:
    pass
q, choix = ed.question_de_securite()
assert "professeur principal" in q and choix[1] == "Mme DURAND", (q, choix)
try:
    ed.repondre(0, "MonMotDePasse&+é")
    raise SystemExit("mauvaise réponse acceptée")
except ed_client.EDError:
    pass
q, choix = ed.question_de_securite()
cn, cv = ed.repondre(1, "MonMotDePasse&+é")
assert ed.compte.prenom == "Siloé"
ed2 = ed_client.EcoleDirecte("siloe.d", "uuid-test", cn, cv)
assert ed2.login("MonMotDePasse&+é").prenom == "Siloé"
print("1. Première connexion + question de vérification : OK")

# ---- 2. synchro complète (notifs et IA simulées)
envoyees, commence = [], {"v": False}
notifs.envoyer = lambda sujet, titre, msg, lien=None, tags=None, bouton_ok=False, priorite=3: envoyees.append((titre, msg, bouton_ok))
notifs.a_commence_depuis = lambda sujet, ts: commence["v"]


def fausse_ia(matiere, annonce, seances, blocs):
    if matiere == "Maths":
        assert seances, "les séances passées devraient être envoyées à l'IA"
    return {"titre": f"Fiche {matiere}", "resume": "Résumé de test.",
            "notions": [{"titre": "Identités remarquables", "explication": "(a+b)² = a² + 2ab + b².",
                         "exemple": "(x+3)² = x² + 6x + 9"},
                        {"titre": "Factoriser", "explication": "Repérer le facteur commun.", "exemple": "3x + 6 = 3(x + 2)"}],
            "a_retenir": ["(a+b)² = a² + 2ab + b²", "(a-b)² = a² - 2ab + b²", "(a+b)(a-b) = a² - b²"],
            "quiz": [{"q": "Développe (x+2)²", "r": "x² + 4x + 4"}, {"q": "Factorise 5x + 10", "r": "5(x + 2)"}],
            "taches": [f"Tâche IA {i+1}" for i in range(len(blocs))],
            "attention": "Vérifie avec ton cours."}


ia.disponible = lambda: True
ia.fiche_et_taches = fausse_ia

tmp = Path(tempfile.mkdtemp())
sync.FICHIER_DONNEES = tmp / "data.enc.json"
shutil.copy(Path(__file__).parent.parent / "config.json", tmp / "config.json")
sync.FICHIER_CONFIG = tmp / "config.json"
os.environ["HOPE_SECRETS"] = json.dumps({"identifiant": "siloe.d", "motdepasse": "MonMotDePasse&+é", "cn": cn, "cv": cv,
                                         "uuid": "uuid-test", "code": "papillon42", "ntfy": "hope-test"})
os.environ["HOPE_URL"] = "https://exemple.github.io/hope/"


def lancer(heure):
    os.environ["HOPE_MAINTENANT"] = f"{AUJ.isoformat()}T{heure}"
    assert sync.main() == 0
    return coffre.dechiffrer(json.loads(sync.FICHIER_DONNEES.read_text()), "papillon42")


d = lancer("18:00")
assert len(d["devoirs"]) == 6, len(d["devoirs"])
evals = {e["matiere"]: e for e in d["evals"]}
assert set(evals) == {"Physique-chimie", "Maths", "Français"}, set(evals)   # physique repérée par le mot « contrôle »
assert evals["Physique-chimie"]["repere"] == "mots" and evals["Maths"]["repere"] == "prof"
assert evals["Maths"]["fiche"]["titre"] == "Fiche Maths"
assert all(b["tache"].startswith("Tâche IA") for b in evals["Maths"]["plan"])
assert all("heure" in b for e in d["evals"] for b in e["plan"])
fr = evals["Français"]["plan"]
assert fr[0]["type"] == "lancement" and fr[0]["date"] == AUJ.isoformat(), fr[0]   # lancement tout de suite
assert fr[1]["date"] == "2026-12-15", fr[1]          # puis vrai plan à J-7
assert len(envoyees) == 1 and "Hope est prêt" in envoyees[0][0], envoyees
# devoirs : un créneau AVANT le jour de rendu, jamais le jour même, et pas plus de 100 min par soir
bd = {b["id"]: b for b in d["blocs_devoirs"] if not b.get("routine")}   # sans les tâches de la semaine (fiches du dimanche)
assert any(b.get("routine") and b["date"] == "2026-12-13" for b in d["blocs_devoirs"])   # fiches : dimanche 13
assert set(bd) == {"dv-11", "dv-16"}, set(bd)          # anglais déjà fait, éval de physique/maths/français à part
for b in bd.values():
    assert b["date"] < b["pour"], b
assert bd["dv-16"]["date"] == "2026-12-20", bd["dv-16"]   # portugais pour le 22 -> 2 jours avant
charge = {}
for b in d["blocs_devoirs"] + [x for e in d["evals"] for x in e["plan"]]:
    charge[b["date"]] = charge.get(b["date"], 0) + b["minutes"]
print("   charge par soir :", dict(sorted(charge.items())))
print("   devoirs placés :", [(b["matiere"], "pour", b["pour"][5:], "->", b["date"][5:], b["heure"]) for b in d["blocs_devoirs"]])
print(f"2. Synchro : {len(d['devoirs'])} devoirs, évals {sorted(evals)}, notif de bienvenue : OK")
for e in d["evals"]:
    print(f"   {e['matiere']} le {e['date']} :", [(b['date'][5:], b['heure'], b['minutes']) for b in e['plan']][:5])

# ---- 3. rappels : pas avant 18h50 le jeudi, puis rappel, relance 30 min après, stop si « c'est parti »
envoyees.clear()
lancer("18:30"); assert not envoyees, envoyees
lancer("18:55"); assert len(envoyees) == 1 and envoyees[0][2] and "Ce soir" in envoyees[0][1], envoyees
lancer("19:10"); assert len(envoyees) == 1
lancer("19:26"); assert len(envoyees) == 2 and "Hope 💛" == envoyees[1][0], envoyees
commence["v"] = True
lancer("19:58"); assert len(envoyees) == 2
print("3. Rappels + relances + arrêt après « C'est parti » : OK")
print("   ", envoyees[0][1])

# ---- 4. nouvelle éval ajoutée plus tard -> notif dédiée
faux.a_venir["2026-12-14"] = [{"idDevoir": 20, "matiere": "ANGLAIS LV1", "interrogation": True, "effectue": False, "donneLe": "2026-12-10"}]
faux.contenus[20] = "<p>Vocabulary test unit 3</p>"
envoyees.clear()
os.environ["HOPE_FORCER"] = "1"
d = lancer("20:10")
assert any("Éval d'Anglais" in t for t, *_ in envoyees), envoyees
print("4. Nouvelle éval détectée + notif :", envoyees[-1][0], "—", envoyees[-1][1])

# ---- 5. mot de passe changé -> notif d'erreur une seule fois par jour, données gardées
secrets = json.loads(os.environ["HOPE_SECRETS"]); secrets["motdepasse"] = "faux"
os.environ["HOPE_SECRETS"] = json.dumps(secrets)
envoyees.clear()
d = lancer("20:20"); d = lancer("20:40")
assert len([e for e in envoyees if "n'arrive pas" in e[0]]) == 1 and d["erreur"] and len(d["evals"]) == 4
print("5. Erreur de connexion signalée une seule fois, données conservées : OK")

json.dump(coffre.dechiffrer(json.loads(sync.FICHIER_DONNEES.read_text()), "papillon42"),
          open(tmp / "clair.json", "w"), ensure_ascii=False, indent=1)
shutil.copy(sync.FICHIER_DONNEES, Path("/tmp/hope-demo.enc.json"))
print("Tout est vert ✅  (données de démo : /tmp/hope-demo.enc.json, code papillon42)")
