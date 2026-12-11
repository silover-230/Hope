"""Fabrique le plan de révision d'une éval (sans IA) et place les blocs dans tes soirées."""
from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]

TACHES_TRAVAIL = [
    "Relis ton cours et surligne les 3 idées les plus importantes",
    "Refais 2 ou 3 exercices du cours sans regarder la correction",
    "Quiz de la fiche Hope : réponds sans regarder, puis vérifie",
    "Explique le chapitre à voix haute, comme si tu l'apprenais à quelqu'un",
    "Reprends ce que tu as raté au quiz et refais-le",
]
TACHES_FINALES = [
    "Révision finale : relis la fiche Hope en entier",
    "Quiz complet sans regarder, puis corrige tes erreurs",
    "Prépare ton sac (trousse, calculatrice, copies) et va dormir tôt",
]


def _bid(*parts) -> str:
    return hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()[:10]


def construire_plan(cle_eval: str, jour_eval: date, aujourd_hui: date, config: dict,
                    trop_tard_ce_soir: bool = False, charge: dict | None = None) -> list[dict]:
    """Liste de blocs {id, date, type, minutes, tache} du premier jour au jour J-1.

    `charge` = minutes déjà prévues par jour (autres évals) : si un soir est plein,
    on n'y ajoute pas de 2e bloc, pour ne pas dépasser minutes_max_par_soir.
    """
    charge = charge or {}
    maxi = int(config.get("minutes_max_par_soir", 100))
    avance = int(config.get("jours_d_avance", 7))
    minutes = int(config.get("minutes_par_bloc", 25))
    debut = max(aujourd_hui, jour_eval - timedelta(days=avance))
    if debut == aujourd_hui and trop_tard_ce_soir and jour_eval - aujourd_hui > timedelta(days=1):
        debut = aujourd_hui + timedelta(days=1)

    blocs: list[dict] = []
    i_travail = 0
    jour = debut
    premier = True
    # Éval lointaine : un petit lancement de 10 min tout de suite, le vrai plan commence à J-7.
    lancement = aujourd_hui + timedelta(days=1 if trop_tard_ce_soir else 0)
    if lancement < debut:
        blocs.append({"type": "lancement", "minutes": 10, "date": lancement.isoformat(),
                      "tache": "Lancement : rassemble ton cours et lis la fiche Hope en entier"})
        premier = False
    while jour < jour_eval:
        reste = (jour_eval - jour).days
        if reste == 1:
            for t, m in zip(TACHES_FINALES, (minutes, minutes, 5)):
                blocs.append({"type": "final", "minutes": m, "tache": t, "date": jour.isoformat()})
        else:
            nb = 2 if reste <= 3 else 1
            if nb == 2 and charge.get(jour.isoformat(), 0) + 2 * minutes > maxi:
                nb = 1
            if reste > 3 and not premier and charge.get(jour.isoformat(), 0) + minutes > maxi:
                nb = 0  # soir déjà plein et éval encore loin : on saute ce jour
            for _ in range(nb):
                if premier:
                    blocs.append({"type": "lancement", "minutes": 10, "date": jour.isoformat(),
                                  "tache": "Lancement : rassemble ton cours et lis la fiche Hope en entier"})
                    premier = False
                    continue
                t = TACHES_TRAVAIL[i_travail % len(TACHES_TRAVAIL)]
                i_travail += 1
                blocs.append({"type": "travail", "minutes": minutes, "tache": t, "date": jour.isoformat()})
        jour += timedelta(days=1)

    if not blocs:  # éval demain matin découverte trop tard : un mini-plan ce soir
        for t, m in zip(TACHES_FINALES, (minutes, minutes, 5)):
            blocs.append({"type": "final", "minutes": m, "tache": t, "date": aujourd_hui.isoformat()})

    for n, b in enumerate(blocs):
        b["id"] = _bid(cle_eval, b["date"], n)
    return blocs


def heure_de_debut(jour: date, config: dict) -> str:
    """Heure où tu peux commencer tes devoirs ce jour-là (fin des cours + trajet + pause)."""
    return config.get("debut_devoirs", {}).get(JOURS[jour.weekday()], "17:30")


def planifier_devoirs(devoirs: list[dict], evals: list[dict], aujourd_hui: date, config: dict,
                      trop_tard_ce_soir: bool = False) -> list[dict]:
    """Donne à chaque devoir un créneau de travail AVANT le jour où il est à rendre.

    Le devoir va idéalement 2 jours avant (réglable). Si ce soir-là est déjà chargé,
    il recule vers aujourd'hui pour ne pas dépasser le temps max par soir.
    """
    avance = int(config.get("devoirs_jours_avant", 2))
    minutes = int(config.get("minutes_par_devoir", 25))
    maxi = int(config.get("minutes_max_par_soir", 100))
    premier_jour = aujourd_hui + timedelta(days=1 if trop_tard_ce_soir else 0)

    charge: dict[date, int] = {}
    for ev in evals:
        for b in ev.get("plan", []):
            d = date.fromisoformat(b["date"])
            charge[d] = charge.get(d, 0) + b["minutes"]

    blocs = []
    for dv in sorted(devoirs, key=lambda x: x["date"]):
        if dv.get("eval") or dv.get("fait_ed"):
            continue
        rendu = date.fromisoformat(dv["date"])
        dernier = rendu - timedelta(days=1)          # au plus tard la veille
        if dernier < aujourd_hui:
            continue
        debut = premier_jour if premier_jour <= dernier else aujourd_hui
        cible = min(dernier, max(debut, rendu - timedelta(days=avance)))
        jours = [cible - timedelta(days=k) for k in range((cible - debut).days + 1)]  # cible, puis plus tôt
        jours += [cible + timedelta(days=k) for k in range(1, (dernier - cible).days + 1)]  # ou plus tard
        choix = next((d for d in jours if charge.get(d, 0) + minutes <= maxi), None)
        if choix is None:
            choix = min(jours, key=lambda d: charge.get(d, 0))
        charge[choix] = charge.get(choix, 0) + minutes
        resume = (dv.get("texte") or "").split("\n")[0].strip()
        blocs.append({
            "id": "dv-" + str(dv["id"]), "type": "devoir", "date": choix.isoformat(), "minutes": minutes,
            "matiere": dv["matiere"], "pour": dv["date"],
            "tache": (resume[:110] + "…") if len(resume) > 110 else (resume or "Faire le devoir"),
        })
    return blocs


def placer_les_blocs(evals: list[dict], config: dict, devoirs_blocs: list[dict] | None = None) -> None:
    """Donne une heure à chaque bloc. Le plus urgent passe en premier dans la soirée."""
    pause = int(config.get("pause_entre_blocs", 5))
    tous = []
    for ev in evals:
        for b in ev.get("plan", []):
            tous.append((ev["date"], 0, b))
    for b in devoirs_blocs or []:
        tous.append((b["pour"], 1, b))
    par_jour: dict[str, list] = {}
    for urgence, sorte, b in sorted(tous, key=lambda x: (x[0], x[1])):
        par_jour.setdefault(b["date"], []).append(b)
    for d, blocs in par_jour.items():
        h, m = map(int, heure_de_debut(date.fromisoformat(d), config).split(":"))
        t = datetime(2000, 1, 1, h, m)
        for b in blocs:
            b["heure"] = t.strftime("%H:%M")
            t += timedelta(minutes=b["minutes"] + pause)


def _hhmm(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


def placer_dans_creneaux(evals: list[dict], devoirs_blocs: list[dict], fenetres: dict[str, list[tuple[int, int]]],
                         aujourd_hui: date, config: dict, minute_actuelle: int | None = None) -> None:
    """Range chaque bloc dans un créneau « Devoirs » de l'emploi du temps.

    Ordre d'essai pour un bloc : son jour prévu, puis les jours d'avant (jusqu'à aujourd'hui),
    puis les jours d'après (jusqu'à la veille de l'éval / du rendu). Un jour sans créneau
    « Devoirs » (jour vide = journée prise) ne reçoit rien. Si vraiment rien ne rentre, le bloc
    reste sur son jour prévu, marqué « en_plus », juste après le dernier créneau.
    """
    pause = int(config.get("pause_entre_blocs", 5))
    libre: dict[str, list[list[int]]] = {d: [[a, b] for a, b in f] for d, f in fenetres.items()}
    t0 = aujourd_hui.isoformat()
    if minute_actuelle is not None and t0 in libre:  # aujourd'hui : on ne place rien dans le passé
        libre[t0] = [[max(a, minute_actuelle), b] for a, b in libre[t0] if b - max(a, minute_actuelle) >= 10]

    tous = [(ev["date"], 0, b) for ev in evals for b in ev.get("plan", [])] + [(b["pour"], 1, b) for b in devoirs_blocs]
    tous.sort(key=lambda x: (x[0], x[2]["date"], x[1]))

    def essayer(jour: str, b: dict) -> bool:
        for f in libre.get(jour, []):
            if f[1] - f[0] >= b["minutes"]:
                b["date"], b["heure"], b["fin"] = jour, _hhmm(f[0]), _hhmm(f[0] + b["minutes"])
                b.pop("en_plus", None)
                f[0] += b["minutes"] + pause
                return True
        return False

    debordement: dict[str, int] = {}
    for limite, _, b in tous:
        prevu = date.fromisoformat(b["date"])
        dernier = date.fromisoformat(limite) - timedelta(days=1)
        ordre = [prevu - timedelta(days=k) for k in range((prevu - aujourd_hui).days + 1)]
        ordre += [prevu + timedelta(days=k) for k in range(1, (dernier - prevu).days + 1)]
        if any(essayer(j.isoformat(), b) for j in ordre if j >= aujourd_hui):
            continue
        # rien ne rentre : sur son jour prévu, après le dernier créneau (ou à 18h)
        jour = max(prevu, aujourd_hui).isoformat()
        if not fenetres.get(jour):
            # jour pris (aucun créneau Devoirs) : on déborde plutôt sur le jour possible le plus proche
            possibles = [j for j in ordre if j >= aujourd_hui and fenetres.get(j.isoformat())]
            if possibles:
                jour = possibles[0].isoformat()
        if jour not in debordement:
            fins = [f[1] for f in fenetres.get(jour, [])]
            debordement[jour] = max(fins) if fins else 18 * 60
        depart = debordement[jour]
        debordement[jour] += b["minutes"] + pause
        b["date"], b["heure"], b["fin"], b["en_plus"] = jour, _hhmm(depart), _hhmm(depart + b["minutes"]), True
