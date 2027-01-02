"""Hope : synchronise le cahier de texte École Directe, prépare les plans et envoie les notifs.

Lancé par GitHub Actions toutes les 30 minutes (voir .github/workflows/hope.yml).
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
import unicodedata
import uuid as uuidlib

import requests
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import ia, notifs
from .coffre import chiffrer, dechiffrer
from .ed_client import EcoleDirecte, EDError, MauvaisIdentifiants, QuestionDeSecuriteDemandee, b64decode_txt
from .analyse import ANALYSE_V, analyser
from .edt import EDTIndisponible, creneaux_du_jour, fenetres_devoirs, lire_depuis_supabase, type_de_semaine
from .plan import (appliquer_reglages, construire_plan, heure_de_debut, placer_dans_creneaux, placer_les_blocs,
                   planifier_devoirs, taches_de_la_semaine)

PARIS = ZoneInfo("Europe/Paris")
RACINE = Path(__file__).resolve().parent.parent
FICHIER_DONNEES = RACINE / "data.enc.json"
FICHIER_CONFIG = RACINE / "config.json"
FICHIER_CAHIER = RACINE / "cahier.enc.json"   # envoyé par le Mac (hope/mac.py)

MOTS_EVAL = re.compile(
    r"(\b[ée]val(uation)?s?\b|\bcontr[ôo]les?\b|\binterro(gation)?s?\b|\bdevoirs? surveill[ée]s?\b"
    r"|\bbac blanc\b|\bépreuve\b|\bQCM not[ée]\b|\b(DS|DST|DM not[ée])\b|\btest\b|\boral not[ée]\b)",
    re.I,
)


# ---------------------------------------------------------------------------- outils
def texte_brut(html_b64: str) -> str:
    brut = b64decode_txt(html_b64 or "")
    brut = re.sub(r"<\s*(br|/p|/div|/li)\s*/?>", "\n", brut, flags=re.I)
    brut = re.sub(r"<li[^>]*>", "• ", brut, flags=re.I)
    brut = re.sub(r"<[^>]+>", "", brut)
    brut = html.unescape(brut).replace("\xa0", " ")
    lignes = [re.sub(r"[ \t]+", " ", l).strip() for l in brut.splitlines()]
    return "\n".join(l for l in lignes if l).strip()


def joli_nom(matiere: str) -> str:
    m = (matiere or "").strip().lower()
    corrections = {"mathematiques": "Maths", "physique-chimie": "Physique-chimie", "francais": "Français",
                   "anglais lv1": "Anglais", "portugais lv2": "Portugais", "option portugais": "Portugais",
                   "svt": "SVT", "eps": "EPS", "creation design": "Création design", "culture design": "Culture design",
                   "histoire-geographie": "Histoire-géo", "histoire geographie": "Histoire-géo"}
    return corrections.get(m, m[:1].upper() + m[1:]) or "Autre"


def maintenant() -> datetime:
    force = os.environ.get("HOPE_MAINTENANT")  # pour les tests
    return datetime.fromisoformat(force).replace(tzinfo=PARIS) if force else datetime.now(PARIS)


def charger_json(p: Path, defaut):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return defaut


def url_du_site() -> str | None:
    if os.environ.get("HOPE_URL"):
        return os.environ["HOPE_URL"]
    repo = os.environ.get("GITHUB_REPOSITORY")
    if repo and "/" in repo:
        proprio, nom = repo.split("/", 1)
        return f"https://{proprio.lower()}.github.io/{nom}/"
    return None


# ---------------------------------------------------------------------------- École Directe
def synchroniser(ed: EcoleDirecte, donnees: dict, config: dict, now: datetime) -> list[dict]:
    """Met à jour devoirs + évals. Renvoie la liste des nouvelles évals."""
    today = now.date()
    horizon = today + timedelta(days=int(config.get("horizon_jours", 28)))
    a_venir = ed.devoirs_a_venir()

    jours_detail: dict[str, list[dict]] = {}

    def detail(d: str) -> list[dict]:
        if d not in jours_detail:
            jours_detail[d] = ed.jour(d)
        return jours_detail[d]

    devoirs = []
    for d in sorted(a_venir):
        try:
            jour_d = date.fromisoformat(d)
        except ValueError:
            continue
        if jour_d < today or jour_d > horizon:
            continue
        contenus = {}
        for m in detail(d):
            af = m.get("aFaire") or {}
            if af:
                contenus[str(m.get("id"))] = {
                    "texte": texte_brut(af.get("contenu", "")),
                    "docs": [doc.get("libelle", "") for doc in af.get("documents", []) if doc.get("libelle")],
                }
        for h in a_venir[d]:
            hid = str(h.get("idDevoir") or h.get("id"))
            c = contenus.get(hid, {"texte": "", "docs": []})
            est_eval = bool(h.get("interrogation")) or bool(MOTS_EVAL.search(c["texte"]))
            devoirs.append({
                "id": hid, "date": d, "matiere": joli_nom(h.get("matiere", "")),
                "matiere_ed": h.get("matiere", ""), "texte": c["texte"], "docs": c["docs"],
                "eval": est_eval, "fait_ed": bool(h.get("effectue")), "donne_le": h.get("donneLe", ""),
                "repere": "prof" if h.get("interrogation") else ("mots" if est_eval else None),
            })
    donnees["devoirs"] = devoirs

    anciennes = {e["cle"]: e for e in donnees.get("evals", [])}
    evals, nouvelles = [], []
    for dv in devoirs:
        if not dv["eval"]:
            continue
        cle = f"{dv['matiere_ed']}|{dv['date']}"
        if cle in anciennes:
            ev = anciennes[cle]
            ev.update({"annonce": dv["texte"], "docs": dv["docs"]})
            evals.append(ev)
            continue
        ev = {"cle": cle, "date": dv["date"], "matiere": dv["matiere"], "annonce": dv["texte"],
              "docs": dv["docs"], "repere": dv["repere"], "trouvee_le": now.isoformat(timespec="minutes")}
        charge: dict[str, int] = {}
        cles_actuelles = {f"{x['matiere_ed']}|{x['date']}" for x in devoirs if x["eval"]}
        for autre in [a for k, a in anciennes.items() if k in cles_actuelles] + nouvelles:
            for b in autre.get("plan", []):
                charge[b["date"]] = charge.get(b["date"], 0) + b["minutes"]
        for b in donnees.get("blocs_devoirs", []):
            charge[b["date"]] = charge.get(b["date"], 0) + b["minutes"]
        ev["analyse"] = analyser(dv["matiere"], dv["texte"])
        ev["plan"] = construire_plan(cle, date.fromisoformat(dv["date"]), today, config,
                                     trop_tard_ce_soir=now.time() >= time(21, 0), charge=charge, analyse=ev["analyse"])
        ev["fiche"] = None
        try:
            ev["seances"] = seances_recentes(detail, dv["matiere_ed"], today, int(config.get("seances_jours", 21)))
        except Exception as e:
            print(f"Séances de {dv['matiere']} non lues : {e}")
            ev["seances"] = []
        if ia.disponible():
            try:
                res = ia.fiche_et_taches(dv["matiere"], dv["texte"], ev["seances"], ev["plan"])
            except Exception as e:  # la fiche est un bonus : elle ne doit jamais bloquer la synchro
                print(f"[IA] fiche non générée pour {dv['matiere']} : {e}")
                res = None
            if res:
                taches = res.pop("taches", []) or []
                if len(taches) == len(ev["plan"]):
                    for b, t in zip(ev["plan"], taches):
                        b["tache"] = str(t)
                ev["fiche"] = res
        evals.append(ev)
        nouvelles.append(ev)

    evals.sort(key=lambda e: e["date"])
    donnees["evals"] = evals
    replanifier(donnees, config, now)
    return nouvelles


def replanifier(donnees: dict, config: dict, now: datetime) -> None:
    """Recalcule les créneaux des devoirs (à chaque synchro) et les heures de tous les blocs."""
    today = now.date()
    evals = [e for e in donnees.get("evals", []) if e["date"] >= today.isoformat()]
    genres = (donnees.get("reglages") or {}).get("genres") or {}   # « Pas ça ? » choisi sur le site
    for e in evals:  # règles changées, ou genre choisi par toi : on refait le plan
        an = e.get("analyse") or {}
        force = genres.get(e["cle"])
        if an.get("v") != ANALYSE_V or (force and an.get("genre") != force) or (not force and an.get("force")):
            e["analyse"] = analyser(e["matiere"], e.get("annonce", ""), force=force)
            e["plan"] = construire_plan(e["cle"], date.fromisoformat(e["date"]), today, config,
                                        trop_tard_ce_soir=now.time() >= time(21, 0), analyse=e["analyse"])
    caches = (donnees.get("reglages") or {}).get("caches") or {}
    for e in evals:
        # on oublie les séances des jours passés, et jamais de révision le jour J (ni après)
        e["plan"] = [b for b in e.get("plan", []) if today.isoformat() <= b["date"] < e["date"] and b["id"] not in caches]
        if "ev-" + e["cle"] in caches:  # éval supprimée sur le site
            e["plan"] = []
        for b in e["plan"]:
            b["matiere"], b["pour"] = e["matiere"], e["date"]
    tous_devoirs = appliquer_reglages(donnees.get("devoirs", []), donnees.get("reglages"), today)
    blocs = planifier_devoirs(tous_devoirs, evals, today, config, trop_tard_ce_soir=now.time() >= time(21, 0))
    blocs += taches_de_la_semaine(config, today)            # ex. organiser tes fiches chaque dimanche
    donnees["taches_de_la_semaine"] = config.get("taches_de_la_semaine") or []   # le site refait le même calcul
    blocs = [b for b in blocs if b["id"] not in caches]  # séances supprimées sur le site
    # « 🔁 Faire autre chose à la place » / « ⏩ Avancer » sur le site : séance mise à un autre jour
    deplaces = (donnees.get("reglages") or {}).get("deplaces") or {}
    def deplacer(b, limite):
        j = deplaces.get(b["id"])
        if isinstance(j, str) and today.isoformat() <= j < limite:
            b["date"], b["deplace"] = j, True
    for b in blocs:
        deplacer(b, b.get("pour", "9999-12-31"))
    for e in evals:
        for b in e.get("plan", []):
            deplacer(b, e["date"])
    estimes = {str(d["id"]): d.get("minutes_estimees") for d in tous_devoirs}
    for d in donnees.get("devoirs", []):  # le site s'en sert pour refaire le même calcul
        if estimes.get(str(d.get("id"))):
            d["minutes_estimees"] = estimes[str(d["id"])]
    jours_edt = donnees.get("edt_jours") or {}
    if jours_edt:
        # Ton emploi du temps décide : les blocs vont dans tes créneaux « Devoirs ».
        fenetres = {d: fenetres_devoirs(items) for d, items in jours_edt.items() if d >= today.isoformat()}
        placer_dans_creneaux(evals, blocs, fenetres, today, config, minute_actuelle=now.hour * 60 + now.minute)
    else:
        placer_les_blocs(evals, config, blocs)
    donnees["evals"] = evals
    donnees["blocs_devoirs"] = blocs


def seances_recentes(detail, matiere_ed: str, today: date, nb_jours: int) -> list[str]:
    textes = []
    for i in range(nb_jours, 0, -1):
        d = today - timedelta(days=i)
        if d.weekday() >= 5:
            continue
        try:
            matieres = detail(d.isoformat())
        except EDError:
            continue
        for m in matieres:
            if m.get("matiere") != matiere_ed:
                continue
            t = texte_brut((m.get("contenuDeSeance") or {}).get("contenu", ""))
            if t:
                textes.append(f"Séance du {d.strftime('%d/%m')} : {t}")
    return textes[-12:]


# ---------------------------------------------------------------------------- notifs
def de(matiere: str) -> str:
    """« de Maths », « d'Anglais »"""
    return ("d'" if matiere[:1].lower() in "aeiouyéèêh" else "de ") + matiere


def date_fr(d: str) -> str:
    jours = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
    mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
            "novembre", "décembre"]
    x = date.fromisoformat(d)
    return f"{jours[x.weekday()]} {x.day} {mois[x.month - 1]}"


def prevenir_nouvelles(nouvelles: list[dict], donnees: dict, sujet: str, lien: str | None, today: date) -> None:
    if not nouvelles:
        return
    if not donnees.get("initialise"):
        noms = ", ".join(f"{e['matiere']} ({date_fr(e['date'])})" for e in nouvelles[:5])
        notifs.envoyer(sujet, "Hope est prêt ✨", f"{len(nouvelles)} éval(s) trouvée(s) : {noms}. Tes plans t'attendent !",
                       lien, ["sparkles"])
        return
    for e in nouvelles:
        jours = (date.fromisoformat(e["date"]) - today).days
        quand = "demain 😬" if jours == 1 else f"dans {jours} jours"
        premier = e["plan"][0] if e["plan"] else None
        suite = (f" Ton plan commence {'aujourd’hui' if premier and premier['date'] == today.isoformat() else 'le ' + date_fr(premier['date'])}."
                 if premier else "")
        notifs.envoyer(sujet, f"📌 Éval {de(e['matiere'])} {quand}",
                       f"{date_fr(e['date'])}.{suite} {'Fiche et plan prêts' if e.get('fiche') else 'Ton plan est prêt'} dans Hope.", lien,
                       ["pushpin"], priorite=4)


RELANCES = [
    "Juste 10 minutes ? Ouvre Hope et lance le minuteur, c'est tout 💛",
    "Le plus dur, c'est de commencer. Premier bloc, et après tu verras 🌱",
    "Petit rappel tout doux : ton premier bloc t'attend 🍊",
    "Tu peux le faire ! Un seul bloc, puis pause 🎧",
    "Allez, on se lance ensemble ? Minuteur, go 🚀",
    "Dernier rappel de la soirée : même 10 minutes, ça compte ✨",
]


def rappels(donnees: dict, config: dict, sujet: str, lien: str | None, now: datetime) -> None:
    today = now.date()
    blocs = sorted([b for e in donnees.get("evals", []) for b in e.get("plan", []) if b["date"] == today.isoformat()]
                   + [b for b in donnees.get("blocs_devoirs", []) if b["date"] == today.isoformat()],
                   key=lambda b: b.get("heure", ""))
    if not blocs:
        return

    heures = sorted(b["heure"] for b in blocs if b.get("heure"))
    h, m = map(int, (heures[0] if heures else heure_de_debut(today, config)).split(":"))
    debut = datetime.combine(today, time(h, m), PARIS)
    hf, mf = map(int, config.get("fin_des_rappels", "21:30").split(":"))
    if not (debut <= now <= datetime.combine(today, time(hf, mf), PARIS)):
        return

    etat = donnees.get("rappels") or {}
    if etat.get("date") != today.isoformat():
        etat = {"date": today.isoformat(), "n": 0, "dernier": None, "commence": False}
    if etat.get("commence"):
        donnees["rappels"] = etat
        return
    minuit = int(datetime.combine(today, time(0, 0), PARIS).timestamp())
    if notifs.a_commence_depuis(sujet, minuit):
        etat["commence"] = True
        donnees["rappels"] = etat
        return

    ecart = int(config.get("minutes_entre_relances", 30))
    if etat["dernier"] and now - datetime.fromisoformat(etat["dernier"]) < timedelta(minutes=ecart - 3):
        return
    if etat["n"] > int(config.get("relances_max", 6)):
        return

    if etat["n"] == 0:
        minutes = sum(b["minutes"] for b in blocs)
        nb_dev = sum(1 for b in blocs if b["type"] == "devoir")
        nb_rev = len(blocs) - nb_dev
        morceaux = []
        if nb_rev:
            morceaux.append(f"{nb_rev} bloc(s) de révision")
        if nb_dev:
            morceaux.append(f"{nb_dev} devoir(s)")
        premier = blocs[0]
        notifs.envoyer(sujet, "C'est l'heure de Hope 🌈",
                       f"Ce soir : {' + '.join(morceaux)} ({minutes} min). Premier pas à {premier.get('heure', '')} : "
                       f"{premier.get('matiere', '')} — {premier['tache']}", lien, ["rainbow"], bouton_ok=True, priorite=4)
    else:
        notifs.envoyer(sujet, "Hope 💛", RELANCES[(etat["n"] - 1) % len(RELANCES)], lien, ["bell"],
                       bouton_ok=True)
    etat["n"] += 1
    etat["dernier"] = now.isoformat(timespec="minutes")
    donnees["rappels"] = etat


# ---------------------------------------------------------------------------- principal
def lire_reglages(donnees: dict, sujet: str, code: str) -> None:
    """Tes devoirs ajoutés et tes « en plusieurs fois », envoyés chiffrés par le site (via ntfy)."""
    if not sujet:
        return
    try:
        r = requests.get(f"https://ntfy.sh/{sujet}-reglages/json", params={"poll": "1", "since": "all"}, timeout=20)
        r.raise_for_status()
    except Exception as e:
        print(f"Réglages du site pas lus ({e}) : on garde les anciens.")
        return
    meilleur = (donnees.get("reglages") or {}).get("t", 0)
    for ligne in r.text.splitlines():
        try:
            msg = json.loads(ligne)
            if msg.get("event") != "message":
                continue
            corps = msg.get("message", "")
            if msg.get("attachment", {}).get("url"):
                corps = requests.get(msg["attachment"]["url"], timeout=20).text
            reg = dechiffrer(json.loads(corps), code)
            if isinstance(reg, dict) and int(reg.get("t", 0)) > meilleur:
                meilleur = int(reg["t"])
                donnees["reglages"] = {"t": meilleur, "decoupes": reg.get("decoupes") or {}, "perso": reg.get("perso") or [],
                                       "genres": reg.get("genres") or {}, "deplaces": reg.get("deplaces") or {},
                                       "caches": reg.get("caches") or {}}
        except Exception:
            continue  # message illisible (pas chiffré avec ton code) : ignoré


def charger_emploi_du_temps(donnees: dict, secrets: dict, now: datetime) -> None:
    """Lit ton emploi du temps (Supabase) et garde tes créneaux des 4 prochaines semaines."""
    if not (secrets.get("edt_email") and secrets.get("edt_mdp")):
        return
    try:
        etat = LIRE_EDT(secrets["edt_email"], secrets["edt_mdp"])
    except (EDTIndisponible, Exception) as e:
        print(f"Emploi du temps non lu : {e} (Hope garde la dernière version)")
        donnees.setdefault("edt_info", {})["erreur"] = str(e)
        return
    today = now.date()
    donnees["edt_jours"] = {(today + timedelta(days=i)).isoformat():
                            creneaux_du_jour(etat, today + timedelta(days=i), today) for i in range(28)}
    donnees["edt_info"] = {"lu": now.isoformat(timespec="minutes"), "semaine": type_de_semaine(etat, today, today),
                           "erreur": None}
    print(f"Emploi du temps lu (semaine « {donnees['edt_info']['semaine']} »).")


LIRE_EDT = lire_depuis_supabase  # remplaçable dans les tests


class SourceCahier:
    """Le cahier de texte déposé par le Mac, présenté comme École Directe pour synchroniser()."""

    def __init__(self, cahier: dict):
        self.cahier = cahier

    def devoirs_a_venir(self) -> dict:
        return self.cahier.get("a_venir") or {}

    def jour(self, d: str) -> list:
        return (self.cahier.get("jours") or {}).get(d) or []


class _SansNavigateur:
    """Ancien mode (requêtes directes), gardé pour les tests : HOPE_MODE=api."""

    def __init__(self, ed):
        self.ed = ed

    def __enter__(self):
        return self.ed

    def __exit__(self, *exc):
        return False


def ouvrir_ecoledirecte(secrets: dict, donnees: dict):
    """Par défaut : un vrai navigateur invisible, avec l'état gardé de la dernière fois."""
    if os.environ.get("HOPE_MODE", "navigateur") == "api":
        return _SansNavigateur(EcoleDirecte(secrets.get("identifiant", ""), secrets.get("uuid") or str(uuidlib.uuid4()),
                                            secrets.get("cn"), secrets.get("cv")))
    from .ed_navigateur import EcoleDirecteNavigateur
    nav = EcoleDirecteNavigateur(secrets.get("identifiant", ""), etat=donnees.get("navigateur"),
                                 capture_echec=os.environ.get("HOPE_CAPTURE"))
    if PREPARER_CONTEXTE:
        nav.preparer_contexte = PREPARER_CONTEXTE
    return nav


PREPARER_CONTEXTE = None  # pour les tests : branche un faux site


def main() -> int:
    secrets = json.loads(os.environ.get("HOPE_SECRETS") or "{}")
    code = secrets.get("code")
    if not code:
        # Pas encore installé : on ne fait rien (et on n'affiche pas d'erreur rouge toutes les 30 min).
        print("HOPE_SECRETS pas encore créé : fais l'installation sur ton Mac (README). Rien à faire pour l'instant.")
        return 0
    sujet = secrets.get("ntfy", "")
    config = charger_json(FICHIER_CONFIG, {})
    lien = url_du_site()
    now = maintenant()

    boite = charger_json(FICHIER_DONNEES, None)
    try:
        donnees = dechiffrer(boite, code) if boite and boite.get("ct") else {}
    except Exception:
        print("Impossible de relire les anciennes données (code Hope changé ?) : on repart de zéro.")
        donnees = {}
    avant = json.dumps(donnees, sort_keys=True, ensure_ascii=False)
    donnees.setdefault("ntfy", sujet)
    donnees["ntfy"] = sujet

    forcer = os.environ.get("HOPE_FORCER") == "1"
    charger_emploi_du_temps(donnees, secrets, now)
    lire_reglages(donnees, sujet, code)

    def signaler(msg: str, titre: str = "Hope n'arrive pas à lire ton cahier de texte 😕") -> None:
        print(msg)
        ancienne = donnees.get("erreur") or {}
        donnees["erreur"] = {"message": msg, "depuis": ancienne.get("depuis") or now.isoformat(timespec="minutes"),
                             "notifiee": ancienne.get("notifiee")}
        if donnees["erreur"]["notifiee"] != now.date().isoformat():
            notifs.envoyer(sujet, titre, msg, lien, ["warning"])
            donnees["erreur"]["notifiee"] = now.date().isoformat()

    def reussite(nouvelles: list[dict], quand: str) -> None:
        prevenir_nouvelles(nouvelles, donnees, sujet, lien, now.date())
        donnees["initialise"] = True
        donnees["maj"] = quand
        donnees["erreur"] = None
        print(f"Synchro OK : {len(donnees.get('devoirs', []))} devoirs, {len(donnees.get('evals', []))} évals,"
              f" {len(nouvelles)} nouvelle(s).")

    if os.environ.get("HOPE_SOURCE", "mac") == "mac":
        # Le Mac lit École Directe et dépose cahier.enc.json ; ici on fait les plans et les notifs.
        cahier = None
        boite_c = charger_json(FICHIER_CAHIER, None)
        if boite_c and boite_c.get("ct"):
            try:
                cahier = dechiffrer(boite_c, code)
            except Exception:
                signaler("Le cahier envoyé par ton Mac ne s'ouvre pas avec ton code Hope : relance l'installation sur le Mac.")
        if cahier and (forcer or cahier.get("genere") != donnees.get("cahier_genere")):
            donnees["cahier_genere"] = cahier.get("genere")
            if cahier.get("erreur"):
                signaler(cahier["erreur"], "Hope a besoin de toi sur ton Mac 💻")
            else:
                try:
                    reussite(synchroniser(SourceCahier(cahier), donnees, config, now), cahier.get("genere"))
                except Exception as e:
                    signaler(f"Problème en lisant le cahier envoyé par ton Mac : {e}")
        if cahier and not cahier.get("erreur") and cahier.get("genere"):
            age = now - datetime.fromisoformat(cahier["genere"]).replace(tzinfo=PARIS)
            if age > timedelta(hours=int(config.get("alerte_mac_heures", 48))):
                signaler(f"Ton Mac n'a pas envoyé ton cahier de texte depuis {age.days} jour(s) : allume-le un moment "
                         "pour que Hope se mette à jour 💻", "Hope attend des nouvelles de ton Mac")
    else:
        dernier = donnees.get("dernier_essai")
        h_min, h_max = config.get("synchro_entre", [6, 22])
        due = not dernier or now - datetime.fromisoformat(dernier) >= timedelta(minutes=int(config.get("synchro_toutes_les_minutes", 55)))
        if forcer or (h_min <= now.hour <= h_max and due):
            donnees["dernier_essai"] = now.isoformat(timespec="minutes")
            try:
                with ouvrir_ecoledirecte(secrets, donnees) as ed:
                    ed.login(secrets.get("motdepasse", ""))
                    nouvelles = synchroniser(ed, donnees, config, now)
                    if hasattr(ed, "etat_a_garder"):
                        donnees["navigateur"] = ed.etat_a_garder()
                reussite(nouvelles, now.isoformat(timespec="minutes"))
            except QuestionDeSecuriteDemandee:
                signaler("École Directe redemande la question de vérification : refais la « première connexion ».")
            except MauvaisIdentifiants:
                signaler("École Directe refuse l'identifiant ou le mot de passe.")
            except Exception as e:
                signaler(f"Problème avec École Directe : {e}")

    replanifier(donnees, config, now)
    rappels(donnees, config, sujet, lien, now)

    apres = json.dumps(donnees, sort_keys=True, ensure_ascii=False)
    if apres != avant:
        FICHIER_DONNEES.write_text(json.dumps(chiffrer(donnees, code)), encoding="utf-8")
        print("Données mises à jour.")
    else:
        print("Rien de neuf.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
