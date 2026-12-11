"""Partie IA (facultative) : Claude écrit la fiche de révision et rend le plan concret.

Sans clé ANTHROPIC_API_KEY, Hope marche quand même : le plan reste générique
et la fiche n'est pas générée.
"""
from __future__ import annotations

import json
import os
import re

import requests

MODELE = os.environ.get("HOPE_MODELE", "claude-haiku-5-5")

CONSIGNE = """Tu aides Siloé, lycéenne en STD2A qui a un TDAH, à réviser une évaluation.
On te donne ce que dit son cahier de texte École Directe : l'annonce de l'éval et le
contenu des dernières séances de la matière. Tu ne connais pas son cours exact : base-toi
sur ces infos et sur le programme du lycée, sans inventer de détails précis (dates, noms
d'exercices, numéros de pages) qui n'y sont pas. Si l'info est trop maigre, reste général
et dis-le dans "attention".

Réponds UNIQUEMENT avec un objet JSON, sans texte autour, de cette forme :
{
  "titre": "titre court du chapitre",
  "resume": "2 phrases simples : de quoi parle le chapitre",
  "notions": [{"titre": "...", "explication": "2-3 phrases claires", "exemple": "un exemple concret"}],
  "a_retenir": ["phrase courte", "..."],
  "quiz": [{"q": "question", "r": "réponse courte"}],
  "taches": ["une tâche concrète par bloc, dans l'ordre"],
  "attention": "ce qu'elle doit vérifier dans son cours"
}
Règles : 3 à 6 notions, 4 à 6 points à retenir, 5 à 8 questions de quiz.
"taches" contient EXACTEMENT le nombre de tâches demandé, chacune faisable dans la durée
du bloc, qui commence par un verbe d'action, et qui reste courte (moins de 20 mots).
Phrases courtes, ton chaleureux et motivant, en français."""


def disponible() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def fiche_et_taches(matiere: str, annonce: str, seances: list[str], blocs: list[dict]) -> dict | None:
    if not disponible():
        return None
    liste_blocs = "\n".join(f"- bloc {i+1} ({b['type']}, {b['minutes']} min, le {b['date']})"
                            for i, b in enumerate(blocs))
    message = (f"Matière : {matiere}\n\nAnnonce de l'éval dans le cahier de texte :\n{annonce or '(pas de détail)'}\n\n"
               f"Contenu des dernières séances :\n" + ("\n---\n".join(seances) or "(rien de noté)") +
               f"\n\nNombre de tâches à écrire : {len(blocs)}\nBlocs prévus :\n{liste_blocs}")
    try:
        r = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"],
                     "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": MODELE, "max_tokens": 3000, "system": CONSIGNE,
                  "messages": [{"role": "user", "content": message[:20000]}]},
            timeout=120,
        )
        r.raise_for_status()
        texte = "".join(c.get("text", "") for c in r.json().get("content", []))
        m = re.search(r"\{.*\}", texte, re.S)
        resultat = json.loads(m.group(0)) if m else None
    except Exception as e:  # l'IA ne doit jamais faire planter Hope
        print(f"[IA] fiche non générée : {e}")
        return None
    if not isinstance(resultat, dict) or not resultat.get("notions"):
        return None
    return resultat
