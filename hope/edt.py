"""Ton emploi du temps (l'appli « emploi du temps », synchronisée par Supabase) vu par Hope.

Hope y lit, pour chaque jour, tes créneaux. Les créneaux « Devoirs » (type « v ») sont ceux
où Hope a le droit de placer révisions et devoirs. Un jour mis en « Jour vide » (journée
prise) n'a plus de créneau « Devoirs » : Hope n'y met rien.

Règles de ton appli, reprises ici :
- la semaine affichée (paire, impaire, vacances…) est celle choisie dans l'appli (state.week) ;
  pour les semaines suivantes, Hope suppose que paire et impaire alternent ;
- « Jour vide » et « Jour de cours manqué » ne valent que pour la semaine en cours.
"""
from __future__ import annotations

import json
import os
from datetime import date, timedelta

import requests

SUPABASE_URL = os.environ.get("HOPE_SUPABASE_URL", "https://jwrgbjflioysmttcgudf.supabase.co")
SUPABASE_CLE = os.environ.get("HOPE_SUPABASE_CLE", "sb_publishable_v52joOn5zmgYV3bBkunY1g_7rYqDDa-")
CLE_EDT = "emploi-du-temps-v1"
TYPES = {"c": "Cours", "v": "Devoirs", "r": "Repas", "f": "Temps libre", "a": "Activité", "o": "Routine",
         "s": "Sport", "t": "Trajet", "d": "Dodo"}


class EDTIndisponible(Exception):
    pass


def lire_depuis_supabase(email: str, motdepasse: str, http=None) -> dict:
    """Se connecte comme ton appli et renvoie l'état de ton emploi du temps."""
    http = http or requests.Session()
    h = {"apikey": SUPABASE_CLE, "Content-Type": "application/json"}
    r = http.post(f"{SUPABASE_URL}/auth/v1/token?grant_type=password", headers=h,
                  json={"email": email, "password": motdepasse}, timeout=30)
    if r.status_code != 200:
        raise EDTIndisponible(f"connexion à l'emploi du temps refusée (HTTP {r.status_code})")
    jeton = r.json().get("access_token")
    r = http.get(f"{SUPABASE_URL}/rest/v1/donnees", params={"select": "cle,valeur", "cle": f"eq.{CLE_EDT}"},
                 headers={**h, "Authorization": f"Bearer {jeton}"}, timeout=30)
    if r.status_code != 200:
        raise EDTIndisponible(f"lecture de l'emploi du temps impossible (HTTP {r.status_code})")
    lignes = r.json()
    if not lignes:
        raise EDTIndisponible("emploi du temps vide (ouvre-le une fois pour qu'il se synchronise)")
    valeur = lignes[0].get("valeur")
    etat = json.loads(valeur) if isinstance(valeur, str) else valeur
    if not isinstance(etat, dict) or "weeks" not in etat:
        raise EDTIndisponible("format d'emploi du temps inconnu")
    return etat


# Tes vacances (dates données par toi) : « debut » = premier jour sans cours, « fin » = jour de la rentrée.
# Modifiables dans Hope (Emploi du temps > ⋯ > Mes vacances) : elles sont alors dans etat["vacances"].
VACANCES_DEFAUT = [
    {"nom": "Vacances de Noël", "debut": "2026-12-17", "fin": "2027-01-04"},
    {"nom": "Vacances d'hiver", "debut": "2027-02-13", "fin": "2027-03-01"},
    {"nom": "Vacances de printemps", "debut": "2027-04-10", "fin": "2027-04-26"},
    {"nom": "Pont de l'Ascension", "debut": "2027-05-05", "fin": "2027-05-10"},
    {"nom": "Grandes vacances", "debut": "2027-07-03", "fin": "2027-09-02"},
]


def vacances_du_jour(etat: dict, jour: date) -> dict | None:
    liste = etat.get("vacances")
    if not isinstance(liste, list):
        liste = VACANCES_DEFAUT
    j = jour.isoformat()
    for v in liste:
        try:
            if v["debut"] <= j < v["fin"]:
                return v
        except (KeyError, TypeError):
            continue
    return None


def lundi(d: date) -> date:
    return d - timedelta(days=d.weekday())


def type_de_semaine(etat: dict, jour: date, aujourd_hui: date) -> str:
    """Semaine choisie dans l'appli pour la semaine en cours ; ensuite paire/impaire alternent."""
    actuelle = etat.get("week") or "paire"
    ecart = (lundi(jour) - lundi(aujourd_hui)).days // 7
    if actuelle in ("paire", "impaire") and ecart % 2 == 1:
        return "impaire" if actuelle == "paire" else "paire"
    return actuelle if actuelle in (etat.get("weeks") or {}) else "paire"


def creneaux_du_jour(etat: dict, jour: date, aujourd_hui: date) -> list[dict]:
    """Créneaux du jour : [{debut, fin, type, nom, detail}] (minutes depuis minuit), triés."""
    di = jour.weekday()
    cle = f"{lundi(aujourd_hui).isoformat()}|{di}"
    meme_semaine = lundi(jour) == lundi(aujourd_hui)
    weeks = etat.get("weeks") or {}
    if meme_semaine and (etat.get("videOn") or {}).get(cle) and cle in (etat.get("jourVides") or {}):
        items = etat["jourVides"][cle] or []
        statut = "vide"
    elif meme_semaine and (etat.get("manques") or {}).get(cle):
        items = list((weeks.get("manque") or [[]] * 7)[di]) + list((etat.get("manqueAjouts") or {}).get(cle) or [])
        statut = "manque"
    elif vacances_du_jour(etat, jour) and weeks.get("vac"):
        semaine = weeks["vac"]                      # jour de vacances : ton modèle « Jour de vacances »
        items = semaine[di] if di < len(semaine) else []
        statut = "vacances"
    else:
        semaine = weeks.get(type_de_semaine(etat, jour, aujourd_hui)) or []
        items = semaine[di] if di < len(semaine) else []
        statut = "normal"
    if meme_semaine and statut in ("normal", "vacances"):   # changements « seulement cette semaine »
        modifs = etat.get("modifs") or {}
        nouveaux = []
        for it in items:
            m = modifs.get(f"{cle}|{it.get('id')}") if isinstance(it, dict) else None
            if m and m.get("cache"):
                continue
            nouveaux.append({**it, **m} if m else it)
        items = nouveaux
    out = []
    for it in items:
        try:
            s, d = int(it["s"]), int(it["d"])
        except (KeyError, TypeError, ValueError):
            continue
        out.append({"debut": s, "fin": s + d, "type": it.get("k", "a"), "nom": it.get("l", ""),
                    "detail": it.get("det", ""), "statut": statut})
    return sorted(out, key=lambda x: x["debut"])


def fenetres_devoirs(creneaux: list[dict]) -> list[tuple[int, int]]:
    """Plages où Hope peut placer du travail : les créneaux « Devoirs » (dans la journée)."""
    return [(c["debut"], min(c["fin"], 24 * 60)) for c in creneaux if c["type"] == "v" and c["fin"] > c["debut"]]
