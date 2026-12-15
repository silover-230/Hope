"""Hope « comprend » ce qu'il y a à réviser, à partir de l'annonce de l'éval (sans IA).

Il repère le GENRE de travail et en déduit combien de séances, combien de temps, et quoi faire :
- par cœur (nombres, vocabulaire, conjugaison, dates, formules…) : séances COURTES (10 min),
  2 fois par soir avec une pause entre les deux, sur 4-5 jours : c'est comme ça qu'on retient ;
- exercices (calculs, équations, échelles…) : séances de 25 min, on refait des exercices ;
- cours à comprendre (texte, roman, séquence, notion…) : 25 min, cartes mentales, expliquer ;
- langue (sans précision) : 15 min, vocabulaire + grammaire + lecture à voix haute ;
- oral : 15 min, répéter à voix haute, chronométré.
C'est une estimation avec des règles simples : Hope peut se tromper si l'annonce est vague.
"""
from __future__ import annotations

import re
import unicodedata

ANALYSE_V = 4  # change quand les règles changent : les plans existants sont refaits

PROFILS = {
    "memo": {"nom": "À apprendre par cœur", "jours": 4, "minutes": 10, "par_soir": 2, "ecart": 45,
             "taches": ["Apprends {s} : lis à voix haute, cache, récite",
                        "Sans regarder : écris {s} de mémoire, puis corrige en couleur",
                        "Récite {s} dans le désordre (ou fais-toi interroger)",
                        "Refais seulement ce que tu as raté hier sur {s}"],
             "finales": [("Dernier tour : récite {s} en entier sans regarder, revois ce que tu rates", 15),
                         ("Petit rappel juste avant de dormir : récite {s} une dernière fois", 5)]},
    "exos": {"nom": "Exercices", "jours": 6, "minutes": 25, "par_soir": 1, "ecart": 0,
             "taches": ["Relis la méthode du cours sur {s} et refais l'exemple",
                        "Fais 3 exercices sur {s} sans regarder la correction",
                        "Corrige-toi, puis refais les exercices ratés sur {s}",
                        "Fais 2 exercices plus difficiles sur {s}",
                        "Chronomètre-toi : 1 exercice de chaque type sur {s}"],
             "finales": [("Refais 1 exercice de chaque type sur {s}, sans aide", 25),
                         ("Relis tes erreurs fréquentes et prépare ton sac (calculatrice !)", 10)]},
    "texte": {"nom": "Cours à comprendre", "jours": 7, "minutes": 25, "par_soir": 1, "ecart": 0,
              "taches": ["Relis tes notes sur {s} et surligne les 3 idées clés",
                         "Fais une carte mentale de {s}",
                         "Explique {s} à voix haute en 2 minutes, sans regarder",
                         "Écris un plan (ou un paragraphe) sur {s}",
                         "Quiz : 5 questions sur {s}, réponds sans regarder"],
              "finales": [("Relis ta carte mentale de {s} et redis les idées clés à voix haute", 20),
                          ("Prépare ton sac et va dormir tôt", 5)]},
    "langue": {"nom": "Langue", "jours": 5, "minutes": 15, "par_soir": 2, "ecart": 45,
               "taches": ["Revois le vocabulaire de {s} : cache la traduction et récite",
                          "Lis le texte ou le dialogue de {s} à voix haute",
                          "Fais 1 exercice de grammaire de {s}",
                          "Écris 5 phrases avec les mots de {s}"],
               "finales": [("Dernier tour du vocabulaire et de la grammaire de {s}", 15),
                           ("Récite les mots que tu rates encore, puis au lit", 5)]},
    "oral": {"nom": "Oral", "jours": 4, "minutes": 15, "par_soir": 2, "ecart": 60,
             "taches": ["Répète {s} à voix haute, une fois en entier",
                        "Répète {s} en te chronométrant",
                        "Répète {s} devant quelqu'un (ou enregistre-toi)"],
             "finales": [("Dernière répétition de {s}, chronométrée", 15),
                         ("Prépare tes notes et ton sac", 5)]},
    "ecriture": {"nom": "Texte à écrire", "jours": 365, "minutes": 40, "par_soir": 1, "ecart": 0, "tous_les": 3,
                 "lancement": "Relis ce que tu as déjà écrit de {s} et note en 3 lignes ce qui va se passer ensuite",
                 "taches": ["Relis ta dernière page, puis écris la suite de {s} (au moins un paragraphe)",
                            "Écris la scène suivante de {s} : qu'est-ce qui se passe maintenant ?",
                            "Continue {s} : fixe-toi un petit objectif (ex. 10 lignes) et tiens-le",
                            "Relis {s} en entier, note ce qui manque, puis écris"],
                 "finales": [("Relis {s} à voix haute, corrige l'orthographe et mets au propre", 45),
                             ("Vérifie la consigne (longueur, nom, titre) et prépare ta copie", 5)]},
    "design": {"nom": "Projet design", "jours": 365, "minutes": 30, "par_soir": 1, "ecart": 0, "chaque_jour": True,
               "taches": ["Avance sur {s} : choisis UNE étape (recherches, croquis, couleur…) et fais-la",
                          "Continue {s} : termine la partie commencée hier",
                          "Prends du recul sur {s} : relis la consigne, qu'est-ce qui manque ?",
                          "Avance sur {s} : 30 min concentrée, sans téléphone"],
               "finales": [("Finitions de {s} : vérifie la consigne point par point (nom, titre, format…)", 30),
                           ("Prépare ce qu'il faut rendre (planche, carnet…) pour demain", 5)]},
    "general": {"nom": "Révision", "jours": 7, "minutes": 25, "par_soir": 1, "ecart": 0,
                "taches": ["Relis ton cours sur {s} et surligne les 3 idées les plus importantes",
                           "Refais 2 ou 3 exercices du cours sans regarder la correction",
                           "Quiz sur {s} : réponds sans regarder, puis vérifie",
                           "Explique {s} à voix haute, comme si tu l'apprenais à quelqu'un",
                           "Reprends ce que tu as raté et refais-le"],
                "finales": [("Révision finale : relis {s} en entier", 25),
                            ("Prépare ton sac (trousse, calculatrice, copies) et va dormir tôt", 5)]},
}

MOTS = {
    "oral": r"\boral|expos[eé]|pr[eé]sentation orale|r[eé]citation",
    "memo": r"chiffres?|nombres?|vocabulaire|\bvocab|lexique|liste de mots|\bmots\b|conjugaison|verbes? irr[eé]guliers?"
            r"|par c(oe|œ)ur|apprendre|\bdates?\b|alphabet|couleurs|jours de la semaine|\bmois\b|d[eé]finitions?"
            r"|formules?|po[eè]me|tables? de",
    "exos": r"exercices?|calculs?|d[eé]velopp|factoris|[eé]quations?|in[eé]quations?|fonctions?|probl[eè]mes?|[eé]chelles?"
            r"|conversions?|statistiques?|g[eé]om[eé]trie|th[eé]or[eè]me|d[eé]riv[eé]|fractions?|pourcentages?|proportionnalit"
            r"|vecteurs?|identit[eé]s remarquables|r[eé]solution",
    "texte": r"\btextes?\b|roman|s[eé]quence|analyse|commentaire|dissertation|\boeuvre|\bœuvre|auteur|mouvement|chapitre"
             r"|notion|courant|artiste|si[eè]cle|r[eé]alisme|po[eé]sie|th[eè]me",
}
DESIGN = r"design|cr[ée]a\b|cr[ée]ation|arts? appliqu|atelier"
TRAVAIL_DESIGN = (r"planche|[ée]val|projet|maquette|carnet|recherches?|rendu|croquis|affiche|dossier|book|esquisse"
                  r"|production|r[ée]alisation|logo|typo|mise en page|illustration")
GROS = r"projet|dossier|expos[ée]|planche|r[ée]daction|dissertation|maquette|\bbook\b"
ECRITURE = (r"[ée]cri(?:re|ture|vez|s|t|ts|te)\b|r[ée]dig|r[ée]daction|texte d'invention|\bincipit|[ée]l[ée]ment perturbateur"
            r"|suite (?:de|du) (?:ton|votre|ce|du|ta) (?:r[ée]cit|roman|texte|histoire)|atelier d'[ée]criture|[ée]crit d'invention")
LANGUES = r"anglais|portugais|espagnol|allemand|italien|lv1|lv2"
SCIENCES = r"math|physique|chimie"
LETTRES = r"fran[cç]ais|histoire|g[eé]o|culture|philo|h2|emc|ses"


def _plat(t: str) -> str:
    return unicodedata.normalize("NFC", (t or "").lower())


def sujet_de(annonce: str, matiere: str) -> str:
    """« Évaluation sur les nombres de 1 à 100 » -> « les nombres de 1 à 100 »."""
    ligne = (annonce or "").strip().split("\n")[0]
    ligne = re.sub(r"^\s*(?:(?:[ée]valuation|[ée]val|contr[ôo]le|interro(?:gation)?|DS|DST|devoir surveill[ée]|test|QCM|oral|expos[ée])"
                   r"\s*(?:not[ée]e?)?\s*(?:de\s+\w+\s*)?(?:sur|:|-|–)?\s*)+", "", ligne, flags=re.I).strip(" .:-–")
    ligne = re.sub(r"^(?:r[ée]viser|apprendre|savoir|conna[iî]tre)\s+", "", ligne, flags=re.I)
    if not ligne or len(ligne) < 3:
        return f"ton cours de {matiere.lower()}"
    return ligne[:70] + ("…" if len(ligne) > 70 else "")


NOMS_GENRES = {"memo": "Par cœur", "exos": "Exercices", "texte": "Cours à comprendre", "ecriture": "Texte à écrire",
               "langue": "Langue", "oral": "Oral", "design": "Projet design", "general": "Révision"}


def analyser(matiere: str, annonce: str, force: str | None = None) -> dict:
    """force : le genre choisi par toi sur le site (« Pas ça ? »), qui passe avant la devinette de Hope."""
    texte, mat = _plat(annonce), _plat(matiere)
    genre = None
    if force in PROFILS:
        genre = force
    elif re.search(MOTS["oral"], texte):
        genre = "oral"
    elif re.search(DESIGN, mat):
        genre = "design"
    elif re.search(MOTS["memo"], texte) and not (re.search(SCIENCES, mat) and re.search(MOTS["exos"], texte)
                                                   and not re.search(r"par c(oe|œ)ur|formules?", texte)):
        genre = "memo"
    elif re.search(ECRITURE, texte):
        genre = "ecriture"
    elif re.search(MOTS["exos"], texte):
        genre = "exos"
    elif re.search(MOTS["texte"], texte):
        genre = "texte"
    elif re.search(LANGUES, mat):
        genre = "langue"
    elif re.search(SCIENCES, mat):
        genre = "exos"
    elif re.search(LETTRES, mat):
        genre = "texte"
    else:
        genre = "general"
    p = PROFILS[genre]
    sujet = sujet_de(annonce, matiere)
    gros = bool(re.search(r"\btout\b|chapitres? \d+ (?:[àa]|et) \d+|s[eé]quences? \d+ (?:[àa]|et) \d+|unit[eé]s? \d+ (?:[àa]|et) \d+"
                          r"|bac blanc|semestre|trimestre", texte))
    jours = p["jours"] + (2 if gros else 0)
    par_soir = p["par_soir"]
    if genre == "ecriture":   # « écris la suite de ton roman », pas « … de Écrire le début d'un roman »
        sujet = ("ton roman" if "roman" in texte else "ta nouvelle" if "nouvelle" in texte
                 else "ton récit" if re.search(r"r[ée]cit|histoire", texte) else "ton texte")
    choisi = {"force": True} if force in PROFILS else {}
    if p.get("tous_les"):
        k = p["tous_les"]
        return {"genre": genre, "nom": p["nom"], "sujet": sujet, "jours": jours, "minutes": p["minutes"], "par_soir": 1,
                "ecart": 0, "tous_les": k, "v": ANALYSE_V, **choisi,
                "resume": f"{p['nom']} : environ {p['minutes']} min tous les {k} jours jusqu'à la date limite "
                          f"(vacances comprises, pas tous les jours), puis la relecture la veille"}
    if p.get("chaque_jour"):
        return {**choisi, "genre": genre, "nom": p["nom"], "sujet": sujet, "jours": jours, "minutes": p["minutes"], "par_soir": 1,
                "ecart": 0, "chaque_jour": True, "v": ANALYSE_V,
                "resume": f"{p['nom']} : 1 séance de {p['minutes']} min chaque jour jusqu'à la date limite, puis les finitions la veille"}
    resume = (f"{p['nom']} : {par_soir} séance{'s' if par_soir > 1 else ''} de {p['minutes']} min par soir"
              f"{' (espacées, pour mieux retenir)' if p['ecart'] else ''}, sur {jours} jours, puis un dernier tour la veille")
    return {"genre": genre, "nom": p["nom"], "sujet": sujet, "jours": jours, "minutes": p["minutes"],
            "par_soir": par_soir, "ecart": p["ecart"], "resume": resume, "v": ANALYSE_V, **choisi}


def taches(analyse: dict) -> tuple[list[str], list[tuple[str, int]]]:
    p = PROFILS[analyse["genre"]]
    s = analyse["sujet"]
    return ([t.format(s=s) for t in p["taches"]], [(t.format(s=s), m) for t, m in p["finales"]])


def minutes_devoir(texte: str, matiere: str) -> int:
    """Temps estimé pour un devoir (non évalué)."""
    t = _plat(texte)
    if re.search(MOTS["memo"], t) or re.search(r"\b(relire|revoir|lire)\b", t):
        return 15
    if re.search(r"r[ée]daction|dissertation|commentaire|expos[eé]|projet|planche|dossier", t):
        return 45
    return 25


def seances_auto(matiere: str, texte: str) -> tuple[int, int] | None:
    """Hope décide tout seul d'étaler un devoir. (nombre de séances, minutes) ; 0 séance = chaque jour.

    - planche, projet, éval… en Création design / Culture design : un peu CHAQUE JOUR jusqu'au rendu ;
    - autre gros devoir (projet, dossier, exposé, rédaction…) : en 3 fois.
    """
    m, t = _plat(matiere), _plat(texte)
    if re.search(DESIGN, m) and re.search(TRAVAIL_DESIGN, t):
        return 0, 30
    if re.search(GROS, t):
        return 3, 30
    return None
