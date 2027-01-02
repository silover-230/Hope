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
                    trop_tard_ce_soir: bool = False, charge: dict | None = None,
                    analyse: dict | None = None) -> list[dict]:
    """Plan de révision adapté à ce qu'il y a à réviser (voir analyse.py).

    Exemple « les nombres en portugais » (par cœur) : 2 séances de 10 min par soir, espacées,
    sur 4 jours, puis un dernier tour la veille. « Développer et factoriser » (exercices) :
    25 min par soir sur 6 jours (2 séances les 3 derniers jours).
    """
    from .analyse import analyser, taches as taches_de
    analyse = analyse or analyser("", "")
    charge = charge or {}
    maxi = int(config.get("minutes_max_par_soir", 100))
    minutes, par_soir, ecart = analyse["minutes"], analyse["par_soir"], analyse["ecart"]
    travail, finales = taches_de(analyse)
    debut = max(aujourd_hui, jour_eval - timedelta(days=analyse["jours"]))
    if debut == aujourd_hui and trop_tard_ce_soir and jour_eval - aujourd_hui > timedelta(days=1):
        debut = aujourd_hui + timedelta(days=1)
    lancement_txt = (f"Lancement : relis la consigne de {analyse['sujet']} et note les étapes à faire"
                     if analyse.get("chaque_jour") else f"Lancement : rassemble tout ce qu'il faut savoir sur {analyse['sujet']}")
    from .analyse import PROFILS
    if PROFILS.get(analyse["genre"], {}).get("lancement"):
        lancement_txt = PROFILS[analyse["genre"]]["lancement"].format(s=analyse["sujet"])

    if analyse.get("tous_les"):
        # projet à avancer petit à petit (ex. un texte à écrire) : une séance tous les k jours, en remontant
        # depuis la veille (relecture), donc régulier jusqu'au bout, vacances comprises
        k = int(analyse["tous_les"])
        veille = jour_eval - timedelta(days=1)
        jours_travail = []
        j = veille - timedelta(days=k)
        while j >= debut:
            jours_travail.append(j)
            j -= timedelta(days=k)
        jours_travail.reverse()
        if not jours_travail and debut < veille:
            jours_travail = [debut]
        blocs = []
        for n, jour in enumerate(jours_travail):
            if n == 0:
                blocs.append({"type": "lancement", "minutes": 20, "tache": lancement_txt, "date": jour.isoformat()})
            else:
                blocs.append({"type": "travail", "minutes": minutes, "tache": travail[(n - 1) % len(travail)],
                              "date": jour.isoformat()})
        jour_fin = veille if veille >= aujourd_hui else aujourd_hui
        for t, m in finales:
            blocs.append({"type": "final", "minutes": m, "tache": t, "date": jour_fin.isoformat()})
        for n, b in enumerate(blocs):
            b["id"] = _bid(cle_eval, b["date"], n)
        return blocs

    blocs: list[dict] = []
    i_travail = 0
    premier = True

    def ajouter(type_, m, t, jour_, espace=False):
        b = {"type": type_, "minutes": m, "tache": t, "date": jour_.isoformat()}
        if espace and ecart:
            b["ecart"] = ecart
        blocs.append(b)

    lancement = aujourd_hui + timedelta(days=1 if trop_tard_ce_soir else 0)
    if lancement < debut:  # éval lointaine : 10 min tout de suite, le vrai plan commence plus tard
        ajouter("lancement", 10, lancement_txt, lancement)
        premier = False
    jour = debut
    while jour < jour_eval:
        reste = (jour_eval - jour).days
        if reste == 1:
            for k, (t, m) in enumerate(finales):
                ajouter("final", m, t, jour, espace=k > 0)
        else:
            nb = par_soir if par_soir > 1 or analyse.get("chaque_jour") else (2 if reste <= 3 else 1)
            if analyse.get("chaque_jour") and not premier:
                ajouter("travail", minutes, travail[i_travail % len(travail)], jour)
                blocs[-1]["chaque_jour"] = True
                i_travail += 1
                jour += timedelta(days=1)
                continue
            if nb >= 2 and charge.get(jour.isoformat(), 0) + nb * minutes > maxi:
                nb = 1
            if reste > 3 and not premier and charge.get(jour.isoformat(), 0) + minutes > maxi:
                nb = 0  # soir déjà plein et éval encore loin : on saute ce jour
            for k in range(nb):
                if premier:
                    ajouter("lancement", 10, lancement_txt, jour)
                    premier = False
                    continue
                t = travail[i_travail % len(travail)]
                i_travail += 1
                ajouter("travail", minutes, t, jour, espace=k > 0)
        jour += timedelta(days=1)

    if not blocs:  # éval demain découverte trop tard : un mini-plan ce soir
        for k, (t, m) in enumerate(finales):
            ajouter("final", m, t, aujourd_hui, espace=k > 0)

    for n, b in enumerate(blocs):
        b["id"] = _bid(cle_eval, b["date"], n)
    return blocs


def heure_de_debut(jour: date, config: dict) -> str:
    """Heure où tu peux commencer tes devoirs ce jour-là (fin des cours + trajet + pause)."""
    return config.get("debut_devoirs", {}).get(JOURS[jour.weekday()], "17:30")


def appliquer_reglages(devoirs: list[dict], reglages: dict | None, aujourd_hui: date) -> list[dict]:
    """Ajoute tes devoirs à toi et tes choix « en plusieurs fois » (faits sur le site) aux devoirs d'École Directe.

    Sans choix de ta part, c'est Hope qui décide (voir analyse.seances_auto).
    """
    reglages = reglages or {}
    decoupes = reglages.get("decoupes") or {}
    caches = reglages.get("caches") or {}
    out = []
    for dv in devoirs:
        if "dv-" + str(dv.get("id")) in caches:  # devoir supprimé sur le site
            continue
        dv = dict(dv)
        r = decoupes.get(str(dv.get("id")))
        if r and r.get("n") not in (None, "auto"):
            dv["seances"], dv["minutes_seance"] = max(0, min(10, int(r["n"]))), int(r.get("m", 0)) or None
        out.append(dv)
    for p in reglages.get("perso") or []:
        try:
            if p["date"] < aujourd_hui.isoformat():
                continue
            dv = {"id": str(p["id"]), "matiere": str(p.get("matiere") or "Perso")[:40], "date": p["date"],
                  "texte": str(p.get("texte") or "")[:300], "perso": True,
                  "minutes_seance": max(5, min(180, int(p.get("m", 25))))}
            if p.get("n") not in (None, "auto"):
                dv["seances"] = max(0, min(10, int(p["n"])))
            out.append(dv)
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _jours_pour(n: int, debut: date, dernier: date) -> list[date]:
    """n jours bien répartis (un jour sur deux si possible), en finissant la veille du rendu."""
    fenetre_debut = max(debut, dernier - timedelta(days=2 * n - 2))
    L = (dernier - fenetre_debut).days + 1
    if n == 1:
        return [dernier]
    return [fenetre_debut + timedelta(days=round(k * (L - 1) / (n - 1))) for k in range(n)]


def planifier_devoirs(devoirs: list[dict], evals: list[dict], aujourd_hui: date, config: dict,
                      trop_tard_ce_soir: bool = False) -> list[dict]:
    """Donne à chaque devoir un (ou plusieurs) créneau(x) de travail AVANT le jour où il est à rendre.

    Un devoir en 1 fois va idéalement 2 jours avant (réglable) ; si ce soir-là est déjà chargé,
    il recule vers aujourd'hui pour ne pas dépasser le temps max par soir.
    Un devoir « en plusieurs fois » (ex. ta créa design en 3 fois) est réparti sur des jours
    différents, un jour sur deux si possible, la dernière séance la veille du rendu.
    """
    from .analyse import minutes_devoir
    avance = int(config.get("devoirs_jours_avant", 2))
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
        estime = minutes_devoir(dv.get("texte", ""), dv.get("matiere", "")) if config.get("minutes_par_devoir") in (None, 25) \
            else int(config["minutes_par_devoir"])
        from .analyse import seances_auto
        n_choisi = dv.get("seances")
        auto = seances_auto(dv.get("matiere", ""), dv.get("texte", "")) if n_choisi is None else None
        if auto:
            n, m_auto = auto
            m_dv = int(dv.get("minutes_seance") or m_auto) if dv.get("perso") else m_auto
        else:
            n = int(n_choisi) if n_choisi is not None else 1
            m_dv = int(dv.get("minutes_seance") or estime)
        dernier = rendu - timedelta(days=1)          # au plus tard la veille
        if dernier < aujourd_hui:
            continue
        debut = premier_jour if premier_jour <= dernier else aujourd_hui
        resume = (dv.get("texte") or "").split("\n")[0].strip()
        resume = (resume[:110] + "…") if len(resume) > 110 else (resume or "Faire le devoir")
        tous = [debut + timedelta(days=k) for k in range((dernier - debut).days + 1)]
        if n == 0:  # chaque jour jusqu'au rendu : une séance par jour, chacune sur SON jour
            for k, jour in enumerate(tous):
                charge[jour] = charge.get(jour, 0) + m_dv
                blocs.append({"id": f"dv-{dv['id']}-{jour.isoformat()}", "dv": str(dv["id"]), "type": "devoir",
                              "date": jour.isoformat(), "minutes": m_dv, "matiere": dv["matiere"], "pour": dv["date"],
                              "tache": resume + " (un peu chaque jour)", "chaque_jour": True})
            dv["minutes_estimees"] = estime
            continue
        if n == 1:
            cible = min(dernier, max(debut, rendu - timedelta(days=avance)))
            cibles = [cible]
        else:
            cibles = _jours_pour(n, debut, dernier)
        pris: list[date] = []
        for k, cible in enumerate(cibles):
            # le jour prévu s'il reste de la place, sinon le plus proche (plus tôt d'abord) pas encore utilisé
            ordre = sorted(tous, key=lambda d: (abs((d - cible).days), d > cible))
            libres = [d for d in ordre if d not in pris] or ordre
            choix = next((d for d in libres if charge.get(d, 0) + m_dv <= maxi), libres[0])
            pris.append(choix)
            charge[choix] = charge.get(choix, 0) + m_dv
            blocs.append({
                "id": "dv-" + str(dv["id"]) + (f"-{k + 1}" if n > 1 else ""), "dv": str(dv["id"]),
                "type": "devoir", "date": choix.isoformat(), "minutes": m_dv,
                "matiere": dv["matiere"], "pour": dv["date"],
                "tache": resume + (f" (séance {k + 1}/{n})" if n > 1 else ""),
            })
        dv["minutes_estimees"] = estime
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
    # les séances que tu as déplacées toi-même passent en premier (elles ont leur place le jour choisi)
    tous.sort(key=lambda x: (0 if x[2].get("deplace") else 1, x[0], x[2]["date"], x[1], 1 if x[2].get("ecart") else 0))

    fin_groupe: dict[tuple, int] = {}  # (jour, matière, échéance) -> fin de la dernière séance placée

    jours_dv: dict[str, set] = {}

    def essayer(jour: str, b: dict) -> bool:
        groupe = (jour, b.get("matiere"), b.get("pour"))
        mini = fin_groupe.get(groupe, -10**6) + int(b.get("ecart", 0)) if b.get("ecart") else -10**6
        for f in libre.get(jour, []):
            depart = max(f[0], mini)
            if f[1] - depart >= b["minutes"]:
                b["date"], b["heure"], b["fin"] = jour, _hhmm(depart), _hhmm(depart + b["minutes"])
                b.pop("en_plus", None)
                if b.get("dv"):
                    jours_dv.setdefault(b["dv"], set()).add(jour)
                f[0] = depart + b["minutes"] + pause
                fin_groupe[groupe] = depart + b["minutes"]
                return True
        return False

    debordement: dict[str, int] = {}
    for limite, _, b in tous:
        prevu = date.fromisoformat(b["date"])
        dernier = date.fromisoformat(limite) - timedelta(days=1)
        ordre = [prevu - timedelta(days=k) for k in range((prevu - aujourd_hui).days + 1)]
        ordre += [prevu + timedelta(days=k) for k in range(1, (dernier - prevu).days + 1)]
        if b.get("deplace"):   # c'est toi qui as choisi ce jour : on n'y touche pas (en plus si pas de place)
            if essayer(b["date"], b):
                continue
            ordre = [prevu]
        elif b.get("chaque_jour"):
            if essayer(b["date"], b):
                continue
            if b["date"] in fenetres and not fenetres[b["date"]]:
                b["saute"] = True  # journée prise : on n'y met pas la séance du jour
                continue
            ordre = [prevu]
        if b.get("dv"):  # devoir en plusieurs fois : éviter un jour où une autre séance du même devoir est déjà
            deja = jours_dv.setdefault(b["dv"], set())
            ordre = [j for j in ordre if j.isoformat() not in deja] + [j for j in ordre if j.isoformat() in deja]
        if any(essayer(j.isoformat(), b) for j in ordre if j >= aujourd_hui):
            continue
        # rien ne rentre : sur son jour prévu, après le dernier créneau (ou à 18h)
        jour = max(prevu, aujourd_hui).isoformat()
        if jour >= limite:  # plus aucun jour avant l'éval / le rendu : on ne rattrape pas le jour J
            b["saute"] = True
            continue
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
    devoirs_blocs[:] = [b for b in devoirs_blocs if not b.get("saute")]
    for ev in evals:
        ev["plan"] = [b for b in ev.get("plan", []) if not b.get("saute")]


JOURS_SEMAINE = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def taches_de_la_semaine(config: dict, aujourd_hui: date, jours: int = 28) -> list[dict]:
    """Tâches qui reviennent chaque semaine (config « taches_de_la_semaine »), ex. organiser tes fiches le dimanche.

    Chaque séance reste sur SON jour (sautée si la journée est prise dans ton emploi du temps).
    """
    blocs = []
    for t in config.get("taches_de_la_semaine") or []:
        try:
            jour_sem = JOURS_SEMAINE.index(str(t["jour"]).lower())
        except (KeyError, ValueError):
            continue
        for k in range(jours):
            j = aujourd_hui + timedelta(days=k)
            if j.weekday() != jour_sem:
                continue
            blocs.append({"id": f"rt-{t.get('id', 'tache')}-{j.isoformat()}", "type": "devoir", "date": j.isoformat(),
                          "minutes": int(t.get("minutes", 30)), "matiere": t.get("matiere", "Organisation"),
                          "pour": (j + timedelta(days=1)).isoformat(), "tache": t.get("tache", "Tâche de la semaine"),
                          "chaque_jour": True, "routine": True})
    return blocs
