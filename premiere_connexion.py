"""Première connexion à École Directe (à lancer UNE fois, toi-même, dans un terminal).

    python premiere_connexion.py

Le script te pose la question de vérification d'École Directe, tu choisis la bonne
réponse, et il t'affiche le texte à coller dans le secret GitHub HOPE_SECRETS.
Ton mot de passe ne quitte pas ce terminal, sauf vers École Directe.
"""
import getpass
import json
import os
import secrets
import string
import sys
import unicodedata
import uuid

os.environ.setdefault("HOPE_DEBUG", "1")  # affiche les codes d'École Directe (jamais ton mot de passe)

from hope.ed_client import EcoleDirecte, EDError, MauvaisIdentifiants, QuestionDeSecuriteDemandee


def demander_code() -> str:
    while True:
        c1 = getpass.getpass("Choisis ton code Hope (au moins 6 caractères, tu le taperas sur ton tél) : ")
        if len(c1) < 6:
            print("  Trop court, au moins 6 caractères 🙂")
            continue
        if getpass.getpass("Retape-le pour vérifier : ") == c1:
            return c1
        print("  Les deux ne sont pas pareils, on recommence.")


def main() -> int:
    print("\n🌈 Hope — première connexion à École Directe\n")
    brut = input("Ton identifiant École Directe : ").strip()
    identifiant = brut  # tel que tapé : la version « recollée » (NFC) n'était plus reconnue par École Directe
    accents = [f"{c} (U+{ord(c):04X})" for c in identifiant if not c.isascii()]
    print(f"   👉 Identifiant : {len(identifiant)} caractères"
          + (f", accents : {', '.join(accents)}" if accents else ", sans accent")
          + (" (accent en 2 morceaux)" if unicodedata.normalize("NFC", brut) != brut else " (accent en 1 morceau)" if accents else ""))
    while True:
        motdepasse = getpass.getpass("Ton mot de passe École Directe (il ne s'affiche pas, c'est normal) : ")
        if getpass.getpass("Retape-le pour être sûre (on ne voit pas ce qu'on tape, une faute arrive vite) : ") == motdepasse:
            break
        print("   Les deux ne sont pas pareils, on recommence (rien n'a été envoyé à École Directe) 🙂")
    if motdepasse != motdepasse.strip():
        print("   (j'ai enlevé un espace en trop au début ou à la fin)")
        motdepasse = motdepasse.strip()
    maj = sum(c.isupper() for c in motdepasse)
    minu = sum(c.islower() for c in motdepasse)
    chif = sum(c.isdigit() for c in motdepasse)
    autres = [c for c in motdepasse if not c.isalnum()]
    print("\n   👉 Voilà ce que tu as tapé (sans le montrer) :")
    print(f"      {len(motdepasse)} caractères : {maj} majuscule(s), {minu} minuscule(s), {chif} chiffre(s)")
    print(f"      symboles : {' '.join(repr(c) for c in autres) if autres else 'aucun'}")
    print("      Compare avec ton vrai mot de passe (attention à la touche Verr. Maj et aux chiffres")
    print("      qui demandent Maj sur un clavier AZERTY).")
    if input("   C'est bien ça ? (o = oui, n = non) : ").strip().lower() not in ("o", "oui", "y"):
        print("\nOk, rien n'a été envoyé à École Directe 🙂 Relance quand tu veux : python premiere_connexion.py")
        return 0
    appareil = str(uuid.uuid4())

    ed = EcoleDirecte(identifiant, appareil)
    try:
        ed.login(motdepasse)
        print("\nConnectée directement, sans question 🎉")
    except QuestionDeSecuriteDemandee:
        question, choix = ed.question_de_securite()
        print(f"\nÉcole Directe demande : {question}")
        for i, c in enumerate(choix, 1):
            print(f"  {i}. {c}")
        while True:
            n = input("Numéro de la bonne réponse : ").strip()
            if n.isdigit() and 1 <= int(n) <= len(choix):
                break
            print("  Tape juste le numéro 🙂")
        cn, cv = ed.repondre(int(n) - 1, motdepasse)
        print("Bonne réponse ✅ On vérifie que la connexion marche sans redemander…")
        ed = EcoleDirecte(identifiant, appareil, cn, cv)
        try:
            ed.login(motdepasse)
        except QuestionDeSecuriteDemandee:
            print("😕 École Directe redemande la question. Réessaie dans quelques minutes ; si ça recommence, "
                  "c'est qu'École Directe a changé quelque chose (voir « Si ça bloque » dans le README).")
            return 1
    except MauvaisIdentifiants as e:
        print(f"\n❌ {e}")
        print("   ⚠️  Ne relance pas tout de suite : trop d'essais ratés peut bloquer ton compte École Directe.")
        print("   Copie les lignes [debug] ci-dessus et envoie-les à Claude 🙂")
        return 1
    except EDError as e:
        print(f"\n❌ {e}")
        return 1

    try:
        a_venir = ed.devoirs_a_venir()
        nb = sum(len(v) for v in a_venir.values())
        print(f"Bonjour {ed.compte.prenom} ! J'ai trouvé {nb} devoir(s) à venir dans ton cahier de texte 📚")
    except EDError as e:
        print(f"Connexion OK, mais le cahier de texte ne répond pas encore ({e}). Ce n'est pas bloquant.")

    print()
    code = demander_code()
    ancien = input("Tu avais déjà un sujet ntfy ? Colle-le (sinon appuie juste sur Entrée) : ").strip()
    alphabet = string.ascii_lowercase + string.digits
    sujet = ancien or "hope-" + "".join(secrets.choice(alphabet) for _ in range(14))

    valeur = {"identifiant": identifiant, "motdepasse": motdepasse, "cn": ed.cn, "cv": ed.cv,
              "uuid": appareil, "code": code, "ntfy": sujet}
    print("\n" + "=" * 70)
    print("✅ C'est bon ! Copie TOUTE la ligne ci-dessous dans le secret GitHub HOPE_SECRETS :\n")
    print(json.dumps(valeur, ensure_ascii=False))
    print("\n" + "=" * 70)
    print(f"\n📱 Dans l'appli ntfy, abonne-toi au sujet : {sujet}")
    print("⚠️  Ne montre cette ligne à personne et ne la mets jamais dans un fichier du dépôt.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
