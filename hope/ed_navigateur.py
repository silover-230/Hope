"""Connexion à École Directe avec un VRAI navigateur (Chromium invisible, via Playwright).

Pourquoi : la page de connexion d'École Directe fait tourner un système anti-robots.
Un programme qui imite seulement les requêtes se fait répondre « mot de passe invalide »
même avec le bon mot de passe. Ici, Hope remplit le vrai formulaire du vrai site, comme toi.

Une fois connectée, Hope lit le cahier de texte depuis la page, avec les mêmes jetons
que le site lui-même.
"""
from __future__ import annotations

import json
import os
import re
import time
from typing import Callable

from .ed_client import (Compte, EDError, MauvaisIdentifiants, QuestionDeSecuriteDemandee,
                        VersionRefusee, b64decode_txt)

SITE = os.environ.get("ED_SITE", "https://www.ecoledirecte.com")
API = os.environ.get("ED_API", "https://api.ecoledirecte.com/v3")
USER_AGENT = os.environ.get("ED_USER_AGENT") or (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/142.0.0.0 Safari/537.36"
)
DEBUG = os.environ.get("HOPE_DEBUG") == "1"
DELAI = int(os.environ.get("HOPE_DELAI_MS", "45000"))


def _log(msg: str) -> None:
    if DEBUG:
        print(f"[debug] {msg}")


# Choix d'une réponse : reçoit (question, [propositions]) et renvoie le numéro (0, 1, 2…).
ChoixQuestion = Callable[[str, list[str]], int]


class EcoleDirecteNavigateur:
    def __init__(self, identifiant: str, etat: dict | None = None, headless: bool = True,
                 capture_echec: str | None = None, _playwright=None):
        self.identifiant = identifiant
        self.etat = etat
        self.headless = headless
        self.capture_echec = capture_echec
        self.compte: Compte | None = None
        self.token: str | None = None
        self.token_2fa: str | None = None
        self.version = os.environ.get("ED_VERSION", "")
        self._pw_ext = _playwright
        self._questions: list = []   # réponses « doubleauth get » vues passer
        self._pw = self._browser = self._context = self.page = None

    # ------------------------------------------------------------------ navigateur
    def __enter__(self):
        if self._pw_ext is None:
            from playwright.sync_api import sync_playwright
            self._pw_cm = sync_playwright()
            self._pw = self._pw_cm.__enter__()
        else:
            self._pw = self._pw_ext
        exe = os.environ.get("HOPE_CHROMIUM") or None
        self._browser = self._pw.chromium.launch(
            headless=self.headless, executable_path=exe, args=["--no-sandbox"])
        self._context = self._browser.new_context(
            storage_state=self.etat or None, locale="fr-FR", timezone_id="Europe/Paris",
            user_agent=USER_AGENT, viewport={"width": 1280, "height": 900})
        if getattr(self, "preparer_contexte", None):  # pour les tests (faux site)
            self.preparer_contexte(self._context)
        self.page = self._context.new_page()
        self.page.on("response", self._noter_jetons)
        return self

    def __exit__(self, *exc):
        try:
            if self._browser:
                self._browser.close()
        finally:
            if self._pw_ext is None and self._pw is not None:
                self._pw_cm.__exit__(*exc)

    def _noter_jetons(self, response) -> None:
        if "api.ecoledirecte.com" not in response.url and API not in response.url:
            return
        if "doubleauth" in response.url and "verbe=get" in response.url:
            self._questions.append(response)  # lue plus tard (pas d'appel bloquant ici)
        h = response.headers
        if h.get("x-token"):
            self.token = h["x-token"]
        if h.get("2fa-token"):
            self.token_2fa = h["2fa-token"]
        m = re.search(r"[?&]v=([0-9.]+)", response.url)
        if m:
            self.version = m.group(1)

    def etat_a_garder(self) -> dict:
        """Cookies + mémoire du site (dont l'« appareil mémorisé ») à réutiliser la prochaine fois."""
        return self._context.storage_state()

    def _capture(self) -> None:
        if self.capture_echec and self.page:
            try:
                self.page.screenshot(path=self.capture_echec, full_page=True)
                print(f"   (capture d'écran de la page enregistrée : {self.capture_echec})")
            except Exception:
                pass

    # ------------------------------------------------------------------ connexion
    def login(self, motdepasse: str, choisir: ChoixQuestion | None = None) -> Compte:
        p = self.page
        est_login = lambda r: "login.awp" in r.url and r.request.method == "POST"
        p.goto(f"{SITE}/login", wait_until="domcontentloaded", timeout=DELAI)
        champ_id = p.get_by_placeholder("Identifiant")
        champ_id.wait_for(timeout=DELAI)
        champ_id.fill(self.identifiant)
        champ_mdp = p.get_by_placeholder("Mot de passe")
        champ_mdp.fill(motdepasse)
        try:
            with p.expect_response(est_login, timeout=DELAI) as info:
                self._cliquer_connexion(champ_mdp)
        except Exception as e:
            if isinstance(e, EDError):
                raise
            self._capture()
            raise EDError("La page de connexion d'École Directe a changé, Hope n'arrive plus à se connecter. "
                          + self._diagnostic()) from None
        rep = self._json(info.value)
        code = self._code(info.value, rep)
        _log(f"/login.awp (navigateur) -> code {code}, message « {rep.get('message', '')} », v={self.version}")

        if code == 250:
            if choisir is None:
                self._capture()
                raise QuestionDeSecuriteDemandee()
            rep, code = self._question(choisir, est_login)

        if code == 505:
            self._capture()
            raise MauvaisIdentifiants(f"Identifiant ou mot de passe refusé (code 505 : « {rep.get('message', '')} »).",
                                      505, rep.get("message"))
        if code == 517:
            raise VersionRefusee(f"Version refusée (code 517 : « {rep.get('message', '')} »).", 517)
        if code != 200:
            self._capture()
            raise EDError(f"Connexion refusée (code {code} : « {rep.get('message', '')} »).", code, rep.get("message"))

        comptes = (rep.get("data") or {}).get("accounts") or []
        eleves = [c for c in comptes if c.get("typeCompte") == "E"] or comptes
        if not eleves:
            raise EDError("Aucun compte élève trouvé.")
        c = eleves[0]
        self.compte = Compte(id=int(c["id"]), prenom=c.get("prenom", ""),
                             type_compte=c.get("typeCompte", "E"), access_token=c.get("accessToken", ""))
        return self.compte

    def _cliquer_connexion(self, champ_mdp) -> None:
        """Le bouton « Connexion »… ou ce qui le remplace si École Directe change sa page.

        On essaie : un bouton au nom proche (Connexion, Se connecter, Valider…), puis le bouton d'envoi
        du formulaire, et en dernier la touche Entrée dans la case du mot de passe.
        """
        p = self.page
        candidats = [
            p.get_by_role("button", name=re.compile(r"^\s*Connexion\s*$", re.I)),
            p.get_by_role("button", name=re.compile(r"connexion|se\s+connecter|connecter|valider|continuer|suivant", re.I)),
            p.locator("form button[type=submit], form input[type=submit]"),
        ]
        fin = time.monotonic() + min(DELAI, 20000) / 1000
        while time.monotonic() < fin:
            for c in candidats:
                try:
                    for i in range(c.count()):
                        el = c.nth(i)
                        if el.is_visible() and el.is_enabled():
                            el.click(timeout=5000)
                            return
                except Exception:
                    continue
            p.wait_for_timeout(500)
        _log("bouton de connexion introuvable : on essaie la touche Entrée")
        champ_mdp.press("Enter")

    def _diagnostic(self) -> str:
        """Ce que Hope voit sur la page (adresse et noms des boutons, jamais ce qui est tapé dans les cases)."""
        p = self.page
        try:
            boutons = p.locator("button, input[type=submit], [role=button], a.btn")
            noms = []
            for i in range(min(boutons.count(), 15)):
                el = boutons.nth(i)
                try:
                    if el.is_visible():
                        t = (el.inner_text(timeout=1000) or el.get_attribute("value") or el.get_attribute("aria-label") or "").strip()
                        if t:
                            noms.append(t.replace("\n", " ")[:40])
                except Exception:
                    continue
            return f"Page : {p.url.split('?')[0]} · titre « {p.title()} » · boutons vus : {noms or 'aucun'}"
        except Exception as e:
            return f"(diagnostic impossible : {e})"

    def _question(self, choisir: ChoixQuestion, est_login) -> tuple[dict, int]:
        p = self.page
        # Le site va chercher la question tout seul : on attend de voir passer sa réponse.
        attente = 0
        while not self._questions and attente < DELAI:
            p.wait_for_timeout(250)
            attente += 250
        if not self._questions:
            self._capture()
            raise EDError("La question de vérification n'est pas arrivée.")
        data = (self._json(self._questions[-1]).get("data") or {})
        question = b64decode_txt(data.get("question", ""))
        props = [b64decode_txt(x) for x in data.get("propositions", [])]
        if not question or not props:
            self._capture()
            raise EDError("La question de vérification n'a pas pu être lue.")
        n = choisir(question, props)
        radios = p.locator("input[type=radio][formcontrolname=reponse]")
        radios.first.wait_for(timeout=DELAI)
        radios.nth(n).check()
        case = p.locator("#saveAppareil")
        if case.count() and not case.is_checked():
            case.check()  # « Se souvenir de cet appareil » : plus de question les prochaines fois
        with p.expect_response(est_login, timeout=DELAI) as info2:
            p.get_by_role("button", name=re.compile(r"Envoyer ma réponse")).click()
        rep = self._json(info2.value)
        code = self._code(info2.value, rep)
        _log(f"/login.awp après la question -> code {code}, message « {rep.get('message', '')} »")
        if code == 250:
            self._capture()
            raise EDError("Mauvaise réponse à la question de vérification (ou nouvelle question).")
        return rep, code

    @staticmethod
    def _json(response) -> dict:
        try:
            return response.json()
        except Exception:
            try:
                return json.loads(response.text())
            except Exception:
                return {}

    @staticmethod
    def _code(response, rep: dict) -> int | None:
        c = response.headers.get("code")  # le site lit le code dans un en-tête…
        try:
            return int(c) if c else int(rep.get("code"))
        except (TypeError, ValueError):
            return None

    # ------------------------------------------------------------------ cahier de texte
    def _api(self, chemin: str) -> dict:
        sep = "&" if "?" in chemin else "?"
        url = f"{API}/{chemin}{sep}v={self.version}" if self.version else f"{API}/{chemin}"
        entetes = {"Content-Type": "application/x-www-form-urlencoded",
                   "Accept": "application/json, text/plain, */*"}
        if self.token:
            entetes["X-Token"] = self.token
        if self.token_2fa:
            entetes["2FA-Token"] = self.token_2fa
        self._attendre_page_prete()
        res = {}
        for essai in range(1, 4):
            _log(f"lecture de {chemin.split('?')[0]} (essai {essai})…")
            res = self.page.evaluate(
                """async ([url, entetes]) => {
                     try {
                       // comme le site : sans cookies (credentials 'include' était refusé par l'API → « Failed to fetch »)
                       const ctrl = new AbortController();
                       const minuteur = setTimeout(() => ctrl.abort(), 20000);  // pas plus de 20 s d'attente
                       const r = await fetch(url, {method: 'POST', headers: entetes, body: 'data={}', signal: ctrl.signal});
                       clearTimeout(minuteur);
                       return {texte: await r.text(), token: r.headers.get('x-token'), statut: r.status};
                     } catch (e) { return {erreur: String(e)}; }
                   }""", [url, entetes])
            if "erreur" not in res:
                break
            _log(f"{chemin.split('?')[0]} -> essai {essai} raté ({res['erreur']}), page {self.page.url}, "
                 f"jeton {'oui' if self.token else 'NON'}, version {self.version or 'inconnue'}")
            self.page.wait_for_timeout(2000 * essai)
        if "erreur" in res:
            self._capture()
            raise EDError(f"Lecture du cahier de texte impossible ({res['erreur']}).")
        if res.get("token"):
            self.token = res["token"]
        try:
            rep = json.loads(res["texte"])
        except ValueError:
            raise EDError(f"Réponse illisible pour {chemin.split('?')[0]}.")
        _log(f"{chemin.split('?')[0]} -> code {rep.get('code')}")
        return rep

    def _attendre_page_prete(self) -> None:
        """Après la connexion, le site change de page : on attend qu'il ait fini avant de lire."""
        if getattr(self, "_page_prete", False):
            return
        p = self.page
        try:
            p.wait_for_url(lambda u: "/login" not in u, timeout=20000)
        except Exception:
            _log(f"la page est restée sur {p.url}")
        try:
            p.wait_for_load_state("networkidle", timeout=20000)
        except Exception:
            pass
        p.wait_for_timeout(1500)
        _log(f"page prête : {p.url}")
        self._page_prete = True

    def devoirs_a_venir(self) -> dict[str, list[dict]]:
        rep = self._api(f"Eleves/{self.compte.id}/cahierdetexte.awp?verbe=get")
        if rep.get("code") != 200:
            raise EDError(f"Cahier de texte indisponible (code {rep.get('code')}).")
        return rep.get("data") or {}

    def jour(self, date: str) -> list[dict]:
        rep = self._api(f"Eleves/{self.compte.id}/cahierdetexte/{date}.awp?verbe=get")
        if rep.get("code") != 200:
            raise EDError(f"Cahier de texte du {date} indisponible (code {rep.get('code')}).")
        return (rep.get("data") or {}).get("matieres") or []
