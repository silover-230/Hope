"""Test : Hope range le travail dans les créneaux « Devoirs » de l'emploi du temps,
et ne met rien un jour mis en « Jour vide » (journée prise).

    python -m tests.test_edt
"""
import json
import os
import shutil
import tempfile
from datetime import date, datetime
from pathlib import Path

os.environ["HOPE_SOURCE"] = "ed"
os.environ["HOPE_MODE"] = "api"

from hope import coffre, edt, notifs, sync
from tests.faux_ecoledirecte import FauxED, brancher


def it(debut, fin, k, nom):
    h1, m1 = map(int, debut.split(":")); h2, m2 = map(int, fin.split(":"))
    return {"s": h1 * 60 + m1, "d": (h2 * 60 + m2) - (h1 * 60 + m1), "k": k, "l": nom, "det": ""}


SEMAINE = [  # lundi -> dimanche, comme dans l'appli
    [it("8:00", "16:30", "c", "Cours"), it("17:30", "19:00", "v", "Devoirs"), it("19:30", "20:00", "r", "Dîner")],
    [it("8:00", "14:00", "c", "Cours"), it("16:30", "18:00", "v", "Devoirs")],
    [it("8:00", "13:00", "c", "Cours"), it("16:30", "18:00", "v", "Devoirs")],
    [it("8:00", "17:30", "c", "Cours"), it("18:30", "19:30", "v", "Devoirs"), it("20:30", "21:00", "v", "Devoirs")],
    [it("8:00", "13:00", "c", "Cours"), it("16:30", "18:00", "v", "Devoirs")],
    [it("8:00", "12:00", "c", "Cours"), it("18:00", "19:30", "v", "Devoirs")],
    [it("14:00", "16:00", "v", "Devoirs")],
]
AUJ = date(2026, 12, 10)  # jeudi
LUNDI = "2026-12-07"
etat = {"week": "paire", "weeks": {"paire": SEMAINE, "impaire": SEMAINE, "vac": [[it("17:00", "20:00", "v", "Devoirs de vacances")]] * 7},
        # samedi 12 décembre : journée prise (Jour vide, avec juste « Tristan »)
        "vacances": [],   # ces tests-là parlent des semaines de cours
        "videOn": {f"{LUNDI}|5": True}, "jourVides": {f"{LUNDI}|5": [it("10:00", "23:00", "a", "Journée avec Tristan")]}}

# ---- 1. lecture de l'emploi du temps
assert edt.type_de_semaine({"week": "paire", "weeks": {}}, date(2026, 12, 17), AUJ) == "impaire"
sam = edt.creneaux_du_jour(etat, date(2026, 12, 12), AUJ)
assert [c["nom"] for c in sam] == ["Journée avec Tristan"] and not edt.fenetres_devoirs(sam)
sam_suivant = edt.creneaux_du_jour(etat, date(2026, 12, 19), AUJ)   # le « jour vide » ne vaut que cette semaine
assert edt.fenetres_devoirs(sam_suivant) == [(18 * 60, 19 * 60 + 30)]
print("1. Lecture : semaine paire/impaire, samedi pris = aucun créneau Devoirs : OK")

# ---- 2. synchro complète avec l'emploi du temps
brancher(FauxED(AUJ))
envoyees = []
notifs.envoyer = lambda sujet, titre, msg, *a, **k: envoyees.append((titre, msg))
notifs.a_commence_depuis = lambda *a: False
sync.LIRE_EDT = lambda email, mdp: etat
tmp = Path(tempfile.mkdtemp())
sync.FICHIER_DONNEES = tmp / "data.enc.json"
shutil.copy(Path(__file__).parent.parent / "config.json", tmp / "config.json")
sync.FICHIER_CONFIG = tmp / "config.json"
os.environ["HOPE_SECRETS"] = json.dumps({"identifiant": "x", "motdepasse": "MonMotDePasse&+é", "cn": "CN-ok", "cv": "CV-ok",
                                         "code": "papillon42", "ntfy": "t", "edt_email": "s@x.fr", "edt_mdp": "m"})
os.environ["HOPE_MAINTENANT"] = "2026-12-10T12:00"
os.environ["HOPE_FORCER"] = "1"
assert sync.main() == 0
d = coffre.dechiffrer(json.loads(sync.FICHIER_DONNEES.read_text()), "papillon42")
blocs = [b for e in d["evals"] for b in e["plan"]] + d["blocs_devoirs"]
fen = {j: edt.fenetres_devoirs(items) for j, items in d["edt_jours"].items()}
assert not [b for b in blocs if b["date"] == "2026-12-12"], "rien le samedi pris"
for b in blocs:
    if b.get("en_plus"):
        continue
    h, m = map(int, b["heure"].split(":")); deb = h * 60 + m
    assert any(a <= deb and deb + b["minutes"] <= z for a, z in fen[b["date"]]), (b, fen[b["date"]])
    assert b["date"] < b["pour"], b
print(f"2. {len(blocs)} blocs, tous dans des créneaux Devoirs, aucun samedi : OK "
      f"({sum(1 for b in blocs if b.get('en_plus'))} en plus faute de place)")
for j in sorted({b['date'] for b in blocs})[:4]:
    print("   ", j, [(b["heure"], b["matiere"], b["minutes"]) for b in sorted(blocs, key=lambda x: x["heure"]) if b["date"] == j])

# ---- 3. le rappel du soir arrive à l'heure du premier créneau, pas avant
envoyees.clear()
os.environ.pop("HOPE_FORCER")
premier = min(b["heure"] for b in blocs if b["date"] == "2026-12-10")
os.environ["HOPE_MAINTENANT"] = "2026-12-10T18:00"
assert sync.main() == 0 and not envoyees, (premier, envoyees)
os.environ["HOPE_MAINTENANT"] = f"2026-12-10T{premier}"
assert sync.main() == 0 and envoyees and "Ce soir" in envoyees[0][1], envoyees
print(f"3. Rappel du soir à {premier} (début du 1er créneau Devoirs) : OK")
# ---- 4. une éval « par cœur » (les nombres en portugais) : séances courtes, 2 par soir, espacées
from hope.analyse import analyser
from hope.plan import construire_plan, placer_dans_creneaux
an = analyser("Portugais", "Évaluation : les nombres de 1 à 100")
assert an["genre"] == "memo" and an["minutes"] == 10 and an["par_soir"] == 2
plan = construire_plan("pt", date(2026, 12, 18), AUJ, {}, analyse=an)
for b in plan:
    b["matiere"], b["pour"] = "Portugais", "2026-12-18"
fen = {f"2026-12-{j}": [(17 * 60 + 30, 19 * 60), (20 * 60 + 30, 21 * 60)] for j in range(10, 18)}
placer_dans_creneaux([{"date": "2026-12-18", "plan": plan}], [], fen, AUJ, {})
par_jour = {}
for b in plan:
    par_jour.setdefault(b["date"], []).append(b)
for j, bs in sorted(par_jour.items()):
    hs = sorted(int(b["heure"][:2]) * 60 + int(b["heure"][3:]) for b in bs)
    if len(bs) >= 2:
        assert hs[1] - hs[0] >= 45, (j, [b["heure"] for b in bs])   # 2e séance au moins 45 min après la 1re
assert all(b["minutes"] <= 15 for b in plan) and "nombres" in plan[1]["tache"]
print("4. Éval par cœur (nombres en portugais) :", an["resume"])
for j, bs in sorted(par_jour.items()):
    print("   ", j, [(b["heure"], b["minutes"], b["tache"][:48]) for b in bs])
# ---- 5. devoir « en plusieurs fois » + devoir ajouté sur le site (reçu chiffré via ntfy)
import json as _json
from hope import sync as _sync
from hope.coffre import chiffrer as _chiffrer
from hope.plan import appliquer_reglages, planifier_devoirs
reg = {"t": 5, "decoupes": {"42": {"n": 3, "m": 45}},
       "perso": [{"id": "p1", "matiere": "Création design", "date": "2026-12-18", "texte": "Finir la planche", "n": 3, "m": 30}]}
class _Rep:
    def __init__(self, t): self.text = t
    def raise_for_status(self): pass
_ligne = _json.dumps({"event": "message", "message": _json.dumps(_chiffrer(reg, "papillon42"))})
_vieux = _json.dumps({"event": "message", "message": "pas chiffré"})
_orig = _sync.requests.get
_sync.requests.get = lambda *a, **k: _Rep(_vieux + "\n" + _ligne)
donnees_r = {"reglages": {"t": 1, "decoupes": {}, "perso": []}}
_sync.lire_reglages(donnees_r, "sujet-test", "papillon42")
_sync.requests.get = _orig
assert donnees_r["reglages"]["t"] == 5 and donnees_r["reglages"]["perso"][0]["id"] == "p1"
dvs = appliquer_reglages([{"id": 42, "matiere": "Création design", "date": "2026-12-21", "texte": "Planche"}],
                         donnees_r["reglages"], AUJ)
bl = planifier_devoirs(dvs, [], AUJ, {})
for dvid in ("42", "p1"):
    jours = [b["date"] for b in bl if b["dv"] == dvid]
    assert len(jours) == 3 and len(set(jours)) == 3, (dvid, jours)
fen = {f"2026-12-{j}": [(17 * 60, 19 * 60)] for j in range(10, 21)}
placer_dans_creneaux([], bl, fen, AUJ, {})
for dvid in ("42", "p1"):
    jours = [b["date"] for b in bl if b["dv"] == dvid]
    assert len(set(jours)) == 3, (dvid, jours)
print("5. En plusieurs fois + devoir ajouté sur le site :", [(b["id"], b["date"], b.get("heure")) for b in bl])
# ---- 6. Hope décide seul : planche de créa design = un peu chaque jour jusqu'au rendu, sauf les journées prises
from hope.analyse import seances_auto
assert seances_auto("Création design", "Planche typographie à rendre") == (0, 30)
assert seances_auto("Culture design", "Évaluation : recherches sur le Bauhaus") == (0, 30)
assert seances_auto("Français", "Rédaction sujet 2") == (3, 30) and seances_auto("Maths", "Exercices 3 et 4") is None
dvs = appliquer_reglages([{"id": 7, "matiere": "Création design", "date": "2026-12-17", "texte": "Planche affiche"}], {}, AUJ)
bl = planifier_devoirs(dvs, [], AUJ, {})
assert [b["date"] for b in bl] == ["2026-12-10", "2026-12-11", "2026-12-12", "2026-12-13", "2026-12-14", "2026-12-15", "2026-12-16"]
fen = {f"2026-12-{j}": [(17 * 60, 19 * 60)] for j in range(10, 21)}
fen["2026-12-12"] = []  # samedi : jour vide
placer_dans_creneaux([], bl, fen, AUJ, {})
jours = [b["date"] for b in bl]
assert "2026-12-12" not in jours and len(jours) == len(set(jours)) == 6, jours
an = analyser("Création design", "Évaluation : planche typographie")
assert an["genre"] == "design" and an.get("chaque_jour")
print("6. Planche de créa : chaque jour sauf le samedi pris :", jours, "|", an["resume"])
# ---- 7. le jour de l'éval : AUCUNE révision ce jour-là (bug du portugais) + suppressions faites sur le site
from hope.analyse import ANALYSE_V as _AV
an_pt = analyser("Portugais", "Évaluation : les nombres de 1 à 100")
plan_pt = construire_plan("pt", date(2026, 12, 14), date(2026, 12, 10), {}, analyse=an_pt)
assert all(b["date"] < "2026-12-14" for b in plan_pt)
cfg = json.loads(Path("config.json").read_text())
fen_j = {f"2026-12-{j}": [{"type": "v", "debut": 17 * 60, "fin": 19 * 60}] for j in range(14, 30)}
donnees_j = {"evals": [{"cle": "pt", "matiere": "Portugais", "date": "2026-12-14", "annonce": "les nombres", "analyse": an_pt,
                        "plan": plan_pt},
                       {"cle": "fr", "matiere": "Français", "date": "2026-12-18", "annonce": "séquence 3",
                        "analyse": analyser("Français", "séquence 3"),
                        "plan": construire_plan("fr", date(2026, 12, 18), date(2026, 12, 14), {}, analyse=analyser("Français", "séquence 3"))}],
             "devoirs": [{"id": 9, "matiere": "Maths", "date": "2026-12-17", "texte": "Exercices 3 et 4"},
                         {"id": 10, "matiere": "SVT", "date": "2026-12-17", "texte": "Lire le doc"}],
             "edt_jours": fen_j,
             "reglages": {"t": 3, "decoupes": {}, "perso": [], "caches": {"dv-10": "2026-12-17", "ev-fr": "2026-12-18"}}}
sync.replanifier(donnees_j, cfg, datetime(2026, 12, 14, 7, 38))
pt = next(e for e in donnees_j["evals"] if e["cle"] == "pt")
assert pt["plan"] == [], pt["plan"]                     # rien à réviser le jour J
fr = next(e for e in donnees_j["evals"] if e["cle"] == "fr")
assert fr["plan"] == []                                  # éval supprimée sur le site
ids = [b["id"] for b in donnees_j.get("blocs_devoirs", [])]
assert "dv-9" in ids and not any(i.startswith("dv-10") for i in ids), ids
print("7. Jour de l'éval de portugais : 0 séance ; devoir et éval supprimés ignorés : OK")
# ---- 8. vacances : ces jours-là, le modèle « Jour de vacances » remplace la semaine paire/impaire
etat_v = dict(etat); etat_v.pop("vacances")          # sans liste à elle : les dates données par Siloé
assert edt.vacances_du_jour(etat_v, date(2026, 12, 17))["nom"] == "Vacances de Noël"
assert edt.vacances_du_jour(etat_v, date(2027, 1, 4)) is None                     # jour de la rentrée : cours
noel = edt.creneaux_du_jour(etat_v, date(2026, 12, 21), AUJ)
assert [c["nom"] for c in noel] == ["Devoirs de vacances"] and noel[0]["statut"] == "vacances"
assert edt.fenetres_devoirs(noel) == [(17 * 60, 20 * 60)]
rentree = edt.creneaux_du_jour(etat_v, date(2027, 1, 4), AUJ)
assert "Cours" in [c["nom"] for c in rentree]
etat_v["vacances"] = [{"nom": "Noël", "debut": "2026-12-19", "fin": "2027-01-04"}]   # liste modifiée dans Hope
assert edt.vacances_du_jour(etat_v, date(2026, 12, 17)) is None
print("8. Vacances (Noël du 17/12 au 4/01, rentrée le 4) et liste modifiable : OK")
# ---- 9. texte à écrire (roman pour le 12 janvier) : un peu tous les 3 jours, vacances comprises ; « Pas ça ? »
an_r = analyser("Français", "Évaluation : écrire le début d'un roman (pitch + élément perturbateur)")
assert an_r["genre"] == "ecriture" and an_r["sujet"] == "ton roman"
assert analyser("Français", "Évaluation sur le roman réaliste")["genre"] == "texte"
plan_r = construire_plan("roman", date(2027, 1, 12), date(2026, 12, 15), {}, analyse=an_r)
jours_r = sorted({b["date"] for b in plan_r})
assert jours_r[0] == "2026-12-15" and jours_r[-1] == "2027-01-11" and "2026-12-16" not in jours_r
assert any("2027-01-04" <= j <= "2027-01-08" for j in jours_r)          # un peu la 1re semaine de la rentrée
assert all(b["date"] < "2027-01-12" for b in plan_r)
donnees_g = {"evals": [{"cle": "fr2", "matiere": "Français", "date": "2027-01-12", "annonce": "Évaluation",
                        "analyse": analyser("Français", "Évaluation"), "plan": []}],
             "devoirs": [], "edt_jours": fen_j, "reglages": {"t": 9, "genres": {"fr2": "ecriture"}}}
sync.replanifier(donnees_g, cfg, datetime(2026, 12, 15, 17, 30))
assert donnees_g["evals"][0]["analyse"]["genre"] == "ecriture" and donnees_g["evals"][0]["plan"]
print("9. Texte à écrire :", len(plan_r), "séances,", jours_r[0], "→", jours_r[-1], "| genre choisi sur le site appliqué : OK")
# ---- 11. « 🔁 Faire autre chose à la place » : séance déplacée au jour choisi (GitHub suit, notifs comprises)
donnees_d = {"evals": [], "edt_jours": fen_j,
             "devoirs": [{"id": 50, "matiere": "Français", "date": "2026-12-22", "texte": "Exercices de grammaire"},
                         {"id": 51, "matiere": "Histoire-géo", "date": "2026-12-17", "texte": "Exercices p. 12"}],
             "reglages": {"t": 11, "deplaces": {"dv-50": "2026-12-14", "dv-51": "2026-12-20"}}}
sync.replanifier(donnees_d, cfg, datetime(2026, 12, 14, 9, 0))
bd = {b["id"]: b for b in donnees_d["blocs_devoirs"]}
assert bd["dv-50"]["date"] == "2026-12-14" and bd["dv-50"].get("heure"), bd["dv-50"]     # français aujourd'hui
assert bd["dv-51"]["date"] != "2026-12-20"          # trop tard (à rendre le 17) : le déplacement est ignoré
print("11. Séance déplacée sur le site -> GitHub la met au jour choisi (et ignore un jour trop tard) : OK")
print("Tout est vert ✅ (emploi du temps)")
