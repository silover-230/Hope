"""Hope sur ton Mac : lit ton cahier de texte École Directe depuis ta connexion de maison,
le chiffre avec ton code Hope et l'envoie dans ton dépôt GitHub. GitHub s'occupe du reste
(plans, « Ma semaine », notifs et relances sur ton iPhone).

    python -m hope.mac installer   # une seule fois (le script installer.sh le lance pour toi)
    python -m hope.mac synchro     # lancé tout seul toutes les heures par macOS (launchd)
    python -m hope.mac etat        # pour voir où en est Hope
    python -m hope.mac edt         # brancher ton appli emploi du temps

Tes secrets (mot de passe École Directe, code Hope, clé GitHub) sont rangés dans le
TROUSSEAU de ton Mac, jamais dans un fichier.
"""
from __future__ import annotations

import base64
import getpass
import hashlib
import json
import os
import secrets as rnd
import string
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from .coffre import chiffrer
from .ed_client import EDError, MauvaisIdentifiants, QuestionDeSecuriteDemandee
from .ed_navigateur import EcoleDirecteNavigateur

PARIS = ZoneInfo("Europe/Paris")
DOSSIER = Path(os.environ.get("HOPE_DOSSIER_MAC") or Path.home() / "Library/Application Support/Hope")
ETAT = DOSSIER / "navigateur.json"           # « appareil mémorisé » (reste sur ton Mac)
CACHE_SEANCES = DOSSIER / "seances.json"     # séances passées déjà lues (elles ne changent plus)
DERNIER = DOSSIER / "dernier_envoi.json"
LANCEMENT = DOSSIER / "dernier_lancement.txt"   # dernière fois que le Mac a demandé à GitHub de refaire le planning
JOURNAL = DOSSIER / "hope.log"
SERVICE = "hope-ecoledirecte"
GITHUB = "https://api.github.com"
FICHIER_CAHIER = "cahier.enc.json"
PREPARER_CONTEXTE = None   # pour les tests (faux site)
TROUSSEAU_FAUX: dict | None = None  # pour les tests (pas de trousseau sous Linux)


def maintenant() -> datetime:
    force = os.environ.get("HOPE_MAINTENANT")
    return datetime.fromisoformat(force).replace(tzinfo=PARIS) if force else datetime.now(PARIS)


def log(msg: str) -> None:
    ligne = f"{maintenant():%Y-%m-%d %H:%M} {msg}"
    print(ligne)
    try:
        DOSSIER.mkdir(parents=True, exist_ok=True)
        with JOURNAL.open("a", encoding="utf-8") as f:
            f.write(ligne + "\n")
    except OSError:
        pass


# ---------------------------------------------------------------------------- trousseau
def _brut_vers_texte(sortie: str) -> str:
    """`security … -w` rend en HEXADÉCIMAL un texte qui contient un accent (« Siloé » -> 53696c6fc3a9…).
    On le reconvertit, et on décode le format « b64: » qu'utilise Hope pour écrire."""
    v = sortie.rstrip("\n")
    if v.startswith("b64:"):
        return base64.b64decode(v[4:]).decode("utf-8")
    if len(v) >= 2 and len(v) % 2 == 0 and all(c in "0123456789abcdef" for c in v):
        try:
            t = bytes.fromhex(v).decode("utf-8")
            if not t.isascii():
                return t
        except ValueError:
            pass
    return v


def trousseau_ecrire(cle: str, valeur: str) -> None:
    valeur = "b64:" + base64.b64encode(valeur.encode("utf-8")).decode("ascii")  # sûr même avec des accents
    if TROUSSEAU_FAUX is not None:
        TROUSSEAU_FAUX[cle] = valeur
        return
    subprocess.run(["security", "add-generic-password", "-U", "-a", cle, "-s", SERVICE,
                    "-T", "/usr/bin/security", "-w", valeur], check=True, capture_output=True)


def trousseau_lire(cle: str) -> str | None:
    if TROUSSEAU_FAUX is not None:
        v = TROUSSEAU_FAUX.get(cle)
        return _brut_vers_texte(v) if v is not None else None
    r = subprocess.run(["security", "find-generic-password", "-a", cle, "-s", SERVICE, "-w"],
                       capture_output=True, text=True)
    return _brut_vers_texte(r.stdout) if r.returncode == 0 else None


def notif_mac(titre: str, message: str) -> None:
    if TROUSSEAU_FAUX is not None:
        return
    msg = message.replace('"', "'")
    subprocess.run(["osascript", "-e", f'display notification "{msg}" with title "{titre}"'],
                   capture_output=True)


# ---------------------------------------------------------------------------- GitHub
class GitHub:
    def __init__(self, depot: str, jeton: str, http=None):
        self.depot, self.http = depot, http or requests.Session()
        self.h = {"Authorization": f"Bearer {jeton}", "Accept": "application/vnd.github+json",
                  "X-GitHub-Api-Version": "2022-11-28"}

    def verifier(self) -> None:
        r = self.http.get(f"{GITHUB}/repos/{self.depot}", headers=self.h, timeout=30)
        if r.status_code != 200:
            raise RuntimeError(f"La clé GitHub n'ouvre pas le dépôt {self.depot} (HTTP {r.status_code}).")

    def envoyer_fichier(self, chemin: str, contenu: bytes, message: str) -> None:
        url = f"{GITHUB}/repos/{self.depot}/contents/{chemin}"
        r = self.http.get(url, headers=self.h, timeout=30)
        sha = r.json().get("sha") if r.status_code == 200 else None
        corps = {"message": message, "content": base64.b64encode(contenu).decode()}
        if sha:
            corps["sha"] = sha
        r = self.http.put(url, headers=self.h, json=corps, timeout=60)
        if r.status_code not in (200, 201):
            raise RuntimeError(f"Envoi de {chemin} refusé par GitHub (HTTP {r.status_code}) : {r.text[:200]}")

    def lancer_hope(self) -> None:
        r = self.http.post(f"{GITHUB}/repos/{self.depot}/actions/workflows/hope.yml/dispatches",
                           headers=self.h, json={"ref": "main", "inputs": {"forcer": "true"}}, timeout=30)
        if r.status_code != 204:
            log(f"(GitHub n'a pas lancé Hope tout de suite : HTTP {r.status_code}, il le fera dans 30 min)")

    def ecrire_secret(self, nom: str, valeur: str) -> bool:
        """Crée le secret HOPE_SECRETS du dépôt (chiffré comme GitHub le demande)."""
        try:
            from nacl import encoding, public
        except ImportError:
            return False
        r = self.http.get(f"{GITHUB}/repos/{self.depot}/actions/secrets/public-key", headers=self.h, timeout=30)
        if r.status_code != 200:
            return False
        cle = r.json()
        boite = public.SealedBox(public.PublicKey(cle["key"].encode(), encoding.Base64Encoder()))
        chiffre = base64.b64encode(boite.encrypt(valeur.encode())).decode()
        r = self.http.put(f"{GITHUB}/repos/{self.depot}/actions/secrets/{nom}", headers=self.h,
                          json={"encrypted_value": chiffre, "key_id": cle["key_id"]}, timeout=30)
        return r.status_code in (201, 204)

    def activer_pages(self) -> bool:
        r = self.http.post(f"{GITHUB}/repos/{self.depot}/pages", headers=self.h,
                           json={"source": {"branch": "main", "path": "/"}}, timeout=30)
        return r.status_code in (201, 409)  # 409 = déjà activé


# ---------------------------------------------------------------------------- lecture du cahier
def lire_cahier(ed, aujourd_hui: date) -> dict:
    """Devoirs à venir + détail des jours à venir + séances des 3 dernières semaines."""
    a_venir = ed.devoirs_a_venir()
    jours: dict[str, list] = {}
    for d in sorted(a_venir):
        try:
            if aujourd_hui <= date.fromisoformat(d) <= aujourd_hui + timedelta(days=28):
                jours[d] = ed.jour(d)
        except (ValueError, EDError) as e:
            log(f"jour {d} non lu : {e}")
    cache = {}
    try:
        cache = json.loads(CACHE_SEANCES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    for i in range(21, 0, -1):
        d = aujourd_hui - timedelta(days=i)
        if d.weekday() >= 5:
            continue
        k = d.isoformat()
        if k not in cache:
            try:
                cache[k] = ed.jour(k)
            except EDError as e:
                log(f"séances du {k} non lues : {e}")
                continue
        jours.setdefault(k, cache[k])
    limite = (aujourd_hui - timedelta(days=30)).isoformat()
    cache = {k: v for k, v in cache.items() if k >= limite}
    try:
        CACHE_SEANCES.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
        CACHE_SEANCES.chmod(0o600)
    except OSError:
        pass
    return {"a_venir": a_venir, "jours": jours}


def ouvrir_navigateur(identifiant: str, etat: dict | None):
    nav = EcoleDirecteNavigateur(identifiant, etat=etat, capture_echec=str(DOSSIER / "echec.png"))
    if PREPARER_CONTEXTE:
        nav.preparer_contexte = PREPARER_CONTEXTE
    return nav


def charger_etat() -> dict | None:
    try:
        return json.loads(ETAT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def garder_etat(etat: dict) -> None:
    DOSSIER.mkdir(parents=True, exist_ok=True)
    ETAT.write_text(json.dumps(etat), encoding="utf-8")
    ETAT.chmod(0o600)


def relancer_hope(gh: GitHub, forcer: bool = False) -> None:
    """Demande à GitHub de refaire le planning (au plus une fois toutes les 50 min).

    Les lancements automatiques de GitHub arrivent parfois avec des heures de retard : tant que ton Mac
    est allumé, c'est lui qui relance Hope, pour que tes notifs et ton emploi du temps restent à jour.
    """
    try:
        dernier = datetime.fromisoformat(LANCEMENT.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        dernier = None
    if not forcer and dernier and maintenant() - dernier < timedelta(minutes=50):
        return
    try:
        gh.lancer_hope()
        LANCEMENT.write_text(maintenant().isoformat(), encoding="utf-8")
    except Exception as e:
        log(f"(GitHub n'a pas pu être relancé : {e})")


def envoyer(gh: GitHub, code: str, cahier: dict, forcer: bool = False) -> bool:
    """Chiffre et envoie le cahier s'il a changé (ou s'il n'a pas été envoyé depuis 6 h)."""
    empreinte = hashlib.sha256(json.dumps({k: cahier.get(k) for k in ("a_venir", "jours", "erreur")},
                                          sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    try:
        avant = json.loads(DERNIER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        avant = {}
    vieux = not avant.get("quand") or maintenant() - datetime.fromisoformat(avant["quand"]) > timedelta(hours=6)
    if not forcer and avant.get("empreinte") == empreinte and not vieux:
        log("Rien de neuf dans le cahier de texte.")
        relancer_hope(gh)
        return False
    boite = chiffrer(cahier, code)
    gh.envoyer_fichier(FICHIER_CAHIER, json.dumps(boite).encode(), "Hope : cahier de texte (chiffré)")
    DERNIER.write_text(json.dumps({"empreinte": empreinte, "quand": maintenant().isoformat()}), encoding="utf-8")
    relancer_hope(gh, forcer=avant.get("empreinte") != empreinte or forcer)
    log("Cahier de texte envoyé à Hope ✅")
    return True


# ---------------------------------------------------------------------------- commandes
def synchro(forcer: bool = False) -> int:
    now = maintenant()
    if not forcer and not (7 <= now.hour <= 22):
        return 0  # la nuit, Hope dort
    identifiant, mdp = trousseau_lire("identifiant"), trousseau_lire("motdepasse")
    code, jeton, depot = trousseau_lire("code"), trousseau_lire("github"), trousseau_lire("depot")
    if not all([identifiant, mdp, code, jeton, depot]):
        log("Hope n'est pas installé (secrets manquants dans le trousseau).")
        return 1
    gh = GitHub(depot, jeton)
    cahier = {"genere": now.isoformat(timespec="minutes"), "source": "mac"}
    try:
        with ouvrir_navigateur(identifiant, charger_etat()) as ed:
            compte = ed.login(mdp)
            cahier.update(lire_cahier(ed, now.date()))
            cahier["prenom"] = compte.prenom
            garder_etat(ed.etat_a_garder())
    except QuestionDeSecuriteDemandee:
        cahier["erreur"] = ("École Directe redemande la question de vérification : sur ton Mac, ouvre le "
                            "Terminal et tape  cd ~/Hope && .venv/bin/python -m hope.mac installer")
    except MauvaisIdentifiants:
        cahier["erreur"] = ("École Directe refuse ton mot de passe (tu l'as changé ?) : sur ton Mac, relance "
                            "l'installation pour le mettre à jour.")
    except Exception as e:
        log(f"Lecture impossible : {e}")
        return 1  # problème passager (pas d'internet…) : on réessaiera dans une heure
    if cahier.get("erreur"):
        log(cahier["erreur"])
        notif_mac("Hope a besoin de toi", cahier["erreur"])
    try:
        envoyer(gh, code, cahier, forcer=forcer)
    except Exception as e:
        log(f"Envoi impossible : {e}")
        return 1
    return 0


def choisir(question: str, choix: list[str]) -> int:
    print(f"\n❓ École Directe demande : {question}")
    for i, c in enumerate(choix, 1):
        print(f"  {i}. {c}")
    while True:
        n = input("Numéro de la bonne réponse : ").strip()
        if n.isdigit() and 1 <= int(n) <= len(choix):
            return int(n) - 1
        print("  Tape juste le numéro 🙂")


def installer() -> int:
    print("\n🌈 Installation de Hope sur ton Mac\n")
    depot = trousseau_lire("depot") or "silover-230/Hope"
    print("1/4 — La clé GitHub (celle que tu viens de créer, elle commence par github_pat_…)")
    jeton = getpass.getpass("   Colle-la ici (elle ne s'affiche pas) : ").strip() or (trousseau_lire("github") or "")
    gh = GitHub(depot, jeton)
    try:
        gh.verifier()
    except Exception as e:
        print(f"❌ {e}\n   Vérifie la clé (accès au dépôt Hope) et relance.")
        return 1
    print("   ✅ Clé GitHub OK")

    print("\n2/4 — École Directe")
    identifiant = input("   Ton identifiant (comme sur le site, avec l'accent) : ").strip()
    print("   ⚠️  Ton mot de passe va s'afficher en clair pour que tu puisses le relire : vérifie que personne ne regarde.")
    mdp = input("   Ton mot de passe : ").strip()
    print("   ⏳ Connexion au vrai site d'École Directe… (20 secondes environ)")
    try:
        with ouvrir_navigateur(identifiant, charger_etat()) as ed:
            compte = ed.login(mdp, choisir)
            print(f"   ✅ Connectée ! Bonjour {compte.prenom} 🎉  Je lis ton cahier de texte…")
            cahier = {"genere": maintenant().isoformat(timespec="minutes"), "source": "mac", "prenom": compte.prenom}
            cahier.update(lire_cahier(ed, maintenant().date()))
            garder_etat(ed.etat_a_garder())
    except MauvaisIdentifiants as e:
        print(f"❌ {e}\n   Rien n'a été installé. Vérifie ton mot de passe sur le site d'École Directe.")
        return 1
    except Exception as e:
        print(f"❌ Ça a coincé : {e}\n   Rien n'a été installé. Envoie une capture à Claude.")
        return 1
    print(f"   📚 {sum(len(v) for v in cahier['a_venir'].values())} devoir(s) à venir trouvés.")

    print("\n3/4 — Ton code Hope (c'est lui que tu taperas sur ton téléphone pour ouvrir Hope)")
    code = trousseau_lire("code")
    if code and input("   Tu as déjà un code Hope sur ce Mac. Le garder ? (o/n) : ").strip().lower() in ("o", "oui", ""):
        pass
    else:
        while True:
            c1 = getpass.getpass("   Choisis-le (au moins 6 caractères, il ne s'affiche pas) : ")
            if len(c1) >= 6 and getpass.getpass("   Retape-le : ") == c1:
                code = c1
                break
            print("   Trop court ou pas pareil, on recommence 🙂")
    sujet = trousseau_lire("ntfy") or "hope-" + "".join(rnd.choice(string.ascii_lowercase + string.digits) for _ in range(14))

    for cle, val in {"depot": depot, "github": jeton, "identifiant": identifiant, "motdepasse": mdp,
                     "code": code, "ntfy": sujet}.items():
        trousseau_ecrire(cle, val)
    print("   🔒 Tout est rangé dans le trousseau de ton Mac.")

    print("\n4/4 — On branche GitHub")
    ok_secret = gh.ecrire_secret("HOPE_SECRETS", json.dumps(secret_github(code, sujet)))
    print("   ✅ Secret HOPE_SECRETS créé" if ok_secret else
          "   ⚠️  Je n'ai pas pu créer le secret : ajoute-le à la main (voir README), avec :\n      "
          + json.dumps({"code": code, "ntfy": sujet}))
    print("   ✅ Site Hope activé" if gh.activer_pages() else "   ⚠️  Active GitHub Pages à la main (voir README)")
    envoyer(gh, code, cahier, forcer=True)

    print("\n" + "=" * 64)
    print("🎉 C'est installé ! Hope lira ton cahier de texte toutes les heures (7h-22h)")
    print("   tant que ton Mac est allumé. Tu n'as plus rien à faire.")
    print(f"\n📱 Dernière chose : dans l'appli ntfy sur ton iPhone, abonne-toi au sujet :\n      {sujet}")
    print(f"🌐 Ton site Hope : https://{depot.split('/')[0].lower()}.github.io/{depot.split('/')[1]}/  (code : ton code Hope)")
    print("=" * 64 + "\n")
    return 0


def secret_github(code: str, sujet: str) -> dict:
    """Ce que GitHub reçoit : ton code Hope, ton sujet ntfy et (si branché) ta connexion d'emploi du temps.
    Jamais ton mot de passe École Directe."""
    s = {"code": code, "ntfy": sujet}
    if trousseau_lire("edt_email") and trousseau_lire("edt_mdp"):
        s.update({"edt_email": trousseau_lire("edt_email"), "edt_mdp": trousseau_lire("edt_mdp")})
    return s


def brancher_emploi_du_temps() -> int:
    """Donne à Hope la connexion de ton appli emploi du temps (Supabase)."""
    from .edt import EDTIndisponible, lire_depuis_supabase
    print("\n🗓️  Brancher ton emploi du temps sur Hope\n")
    code, sujet, jeton, depot = (trousseau_lire(k) for k in ("code", "ntfy", "github", "depot"))
    if not all([code, sujet, jeton, depot]):
        print("❌ Hope n'est pas encore installé sur ce Mac : fais d'abord l'installation.")
        return 1
    email = input("   L'adresse mail de ton appli emploi du temps : ").strip()
    print("   ⚠️  Le mot de passe va s'afficher en clair pour que tu puisses le relire.")
    mdp = input("   Son mot de passe : ").strip()
    try:
        etat = lire_depuis_supabase(email, mdp)
    except EDTIndisponible as e:
        print(f"❌ {e}. Vérifie l'adresse et le mot de passe (ceux de ton appli emploi du temps) et relance.")
        return 1
    nb = sum(len(j) for j in (etat.get("weeks") or {}).get(etat.get("week") or "paire", []))
    print(f"   ✅ Emploi du temps trouvé ! Semaine affichée : « {etat.get('week')} », {nb} créneaux.")
    trousseau_ecrire("edt_email", email)
    trousseau_ecrire("edt_mdp", mdp)
    gh = GitHub(depot, jeton)
    if not gh.ecrire_secret("HOPE_SECRETS", json.dumps(secret_github(code, sujet))):
        print("❌ Je n'ai pas pu mettre à jour le secret GitHub (la clé GitHub a-t-elle la permission Secrets ?).")
        return 1
    gh.lancer_hope()
    print("   ✅ C'est branché ! Dans quelques minutes, « Ma semaine » affichera ta journée entière,")
    print("      et Hope rangera ton travail dans tes créneaux « Devoirs ».\n")
    return 0


def etat() -> int:
    print(f"Dépôt : {trousseau_lire('depot')}   ·   identifiant : {'oui' if trousseau_lire('identifiant') else 'NON'}"
          f"   ·   appareil mémorisé : {'oui' if ETAT.exists() else 'NON'}")
    try:
        print("Dernier envoi :", json.loads(DERNIER.read_text())["quand"])
    except Exception:
        print("Dernier envoi : jamais")
    try:
        print("\nDernières lignes du journal :\n" + "".join(JOURNAL.read_text(encoding="utf-8").splitlines(True)[-8:]))
    except OSError:
        pass
    return 0


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    cmd = argv[0] if argv else "synchro"
    if cmd == "installer":
        return installer()
    if cmd == "synchro":
        return synchro(forcer="--maintenant" in argv)
    if cmd == "etat":
        return etat()
    if cmd == "edt":
        return brancher_emploi_du_temps()
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
