"""Première connexion à École Directe (à lancer UNE fois, toi-même, dans le terminal).

    python premiere_connexion.py

Hope ouvre le vrai site d'École Directe dans un navigateur invisible, remplit le
formulaire avec ce que tu tapes, te pose la question de vérification, et coche
« Se souvenir de cet appareil ». Il garde cet « appareil mémorisé » (chiffré avec ton
code Hope) pour que les synchros automatiques ne reposent plus la question.
"""
import getpass
import json
import os
import secrets
import string
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("HOPE_DEBUG", "1")  # affiche les codes d'École Directe (jamais ton mot de passe)

from hope.coffre import chiffrer, dechiffrer
from hope.ed_client import EDError, MauvaisIdentifiants, QuestionDeSecuriteDemandee
from hope.ed_navigateur import EcoleDirecteNavigateur

RACINE = Path(__file__).resolve().parent
DONNEES = RACINE / "data.enc.json"
CAPTURE = RACINE / "echec_connexion.png"
PREPARER_CONTEXTE = None  # pour les tests
ENVOYER = True            # pour les tests


def demander_code() -> str:
    while True:
        c1 = getpass.getpass("Choisis ton code Hope (au moins 6 caractères, tu le taperas sur ton tél) : ")
        if len(c1) < 6:
            print("  Trop court, au moins 6 caractères 🙂")
            continue
        if getpass.getpass("Retape-le pour vérifier : ") == c1:
            return c1
        print("  Les deux ne sont pas pareils, on recommence.")


def choisir(question: str, choix: list[str]) -> int:
    print(f"\n❓ École Directe demande : {question}")
    for i, c in enumerate(choix, 1):
        print(f"  {i}. {c}")
    while True:
        n = input("Numéro de la bonne réponse : ").strip()
        if n.isdigit() and 1 <= int(n) <= len(choix):
            return int(n) - 1
        print("  Tape juste le numéro 🙂")


def envoyer_sur_github() -> bool:
    if not ENVOYER:
        return False
    try:
        subprocess.run(["git", "add", "data.enc.json"], cwd=RACINE, check=True)
        subprocess.run(["git", "commit", "-m", "Hope : première connexion (appareil mémorisé, chiffré)"],
                       cwd=RACINE, check=True, capture_output=True)
        subprocess.run(["git", "push"], cwd=RACINE, check=True)
        return True
    except Exception as e:
        print(f"   (envoi automatique impossible : {e})")
        return False


def main() -> int:
    print("\n🌈 Hope — première connexion à École Directe (avec un vrai navigateur)\n")
    identifiant = input("Ton identifiant École Directe (comme sur le site, avec l'accent) : ").strip()
    print("⚠️  Ton mot de passe va s'afficher en clair pour que tu puisses le relire : vérifie que personne ne regarde.")
    motdepasse = input("Ton mot de passe École Directe : ").strip()

    if CAPTURE.exists():
        CAPTURE.unlink()
    print("\n⏳ J'ouvre le site d'École Directe… (ça peut prendre 20 secondes)")
    try:
        nav = EcoleDirecteNavigateur(identifiant, capture_echec=str(CAPTURE))
        if PREPARER_CONTEXTE:
            nav.preparer_contexte = PREPARER_CONTEXTE
        with nav as ed:
            compte = ed.login(motdepasse, choisir)
            print(f"\n✅ Connectée ! Bonjour {compte.prenom} 🎉")
            try:
                a_venir = ed.devoirs_a_venir()
                print(f"📚 J'ai trouvé {sum(len(v) for v in a_venir.values())} devoir(s) à venir dans ton cahier de texte.")
            except EDError as e:
                print(f"(le cahier de texte ne répond pas encore : {e} — pas grave)")
            etat = ed.etat_a_garder()
    except MauvaisIdentifiants as e:
        print(f"\n❌ {e}")
        print("   Même avec le vrai site, École Directe refuse. Envoie à Claude une capture de ce terminal")
        print(f"   et de l'image {CAPTURE.name} (dans la liste des fichiers, à gauche). Ne relance pas tout de suite.")
        return 1
    except QuestionDeSecuriteDemandee:
        print("\n❌ La question de vérification est revenue après ta réponse. Envoie une capture à Claude.")
        return 1
    except Exception as e:
        print(f"\n❌ Ça a coincé : {e}")
        print(f"   Envoie à Claude une capture de ce terminal et de l'image {CAPTURE.name} si elle existe.")
        return 1

    print()
    code = demander_code()
    ancien = input("Tu avais déjà un sujet ntfy ? Colle-le (sinon appuie juste sur Entrée) : ").strip()
    alphabet = string.ascii_lowercase + string.digits
    sujet = ancien or "hope-" + "".join(secrets.choice(alphabet) for _ in range(14))

    donnees = {}
    if DONNEES.exists():
        try:
            donnees = dechiffrer(json.loads(DONNEES.read_text(encoding="utf-8")), code)
        except Exception:
            donnees = {}  # autre code Hope : on repart de zéro
    donnees.update({"navigateur": etat, "ntfy": sujet, "erreur": None})
    DONNEES.write_text(json.dumps(chiffrer(donnees, code)), encoding="utf-8")
    print("🔒 « Appareil mémorisé » enregistré (chiffré avec ton code Hope).")
    envoye = envoyer_sur_github()
    print("☁️  Envoyé sur GitHub ✅" if envoye else
          "☁️  Tape ces 3 lignes pour l'envoyer sur GitHub :\n"
          "    git add data.enc.json\n    git commit -m \"premiere connexion\"\n    git push")

    valeur = {"identifiant": identifiant, "motdepasse": motdepasse, "code": code, "ntfy": sujet}
    print("\n" + "=" * 70)
    print("✅ Dernière étape ! Copie TOUTE la ligne ci-dessous dans le secret GitHub HOPE_SECRETS :\n")
    print(json.dumps(valeur, ensure_ascii=False))
    print("\n" + "=" * 70)
    print(f"\n📱 Dans l'appli ntfy, abonne-toi au sujet : {sujet}")
    print("⚠️  Ne montre cette ligne à personne et ne la mets jamais dans un fichier du dépôt.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
