"""Petit client pour l'API (non officielle) d'École Directe.

École Directe n'a pas d'API publique : ce client fait comme les bibliothèques
open source qui s'y connectent (litedirecte, mise à jour en décembre 2026,
blocksdirecte utilisée par l'appli Papillon, PyDirecte).
Si École Directe change quelque chose, il faudra peut-être mettre à jour
ED_VERSION (voir README.md).
"""
from __future__ import annotations

import base64
import json
import os
import re
import urllib.parse
from dataclasses import dataclass

import requests

API = "https://api.ecoledirecte.com/v3"
# Même version et même format que le site www.ecoledirecte.com (observé le 11/12/2026).
ED_VERSION = os.environ.get("ED_VERSION", "4.104.7")
USER_AGENT = os.environ.get("ED_USER_AGENT") or (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/142.0.0.0 Safari/537.36"
)
DEBUG = os.environ.get("HOPE_DEBUG") == "1"


class EDError(Exception):
    """Erreur générale École Directe."""

    def __init__(self, message: str, code=None, message_ed: str | None = None):
        super().__init__(message)
        self.code = code
        self.message_ed = message_ed


class MauvaisIdentifiants(EDError):
    """Identifiant ou mot de passe refusé."""


class QuestionDeSecuriteDemandee(EDError):
    """École Directe veut que tu répondes à la question de vérification."""

    def __init__(self):
        super().__init__("École Directe demande la question de vérification.", 250)


class VersionRefusee(EDError):
    """École Directe refuse la version d'appli utilisée (code 517)."""


def b64decode_txt(value: str) -> str:
    """Les textes d'École Directe sont souvent en base64 (et parfois encodés URL)."""
    if not value:
        return ""
    try:
        txt = base64.b64decode(value).decode("utf-8")
    except Exception:
        return value
    try:
        return urllib.parse.unquote(txt)
    except Exception:
        return txt


@dataclass
class Compte:
    id: int
    prenom: str
    type_compte: str
    access_token: str


class EcoleDirecte:
    def __init__(self, identifiant: str, uuid: str, cn: str | None = None, cv: str | None = None,
                 http: requests.Session | None = None):
        self.identifiant = identifiant
        self.uuid = uuid
        self.cn = cn
        self.cv = cv
        self.token: str | None = None       # X-Token
        self.token_2fa: str | None = None   # 2FA-Token
        self.gtk: str | None = None
        self.cookies_gtk: str = ""        # TOUS les cookies reçus avec le GTK (il y en a 2)
        self.compte: Compte | None = None
        self._propositions: list[str] = []
        self.http = http or requests.Session()
        # L'API vérifie d'où vient la demande (en-têtes Origin et Referer) : on dit, comme le site,
        # qu'elle vient de www.ecoledirecte.com. Sans ça, elle peut refuser un bon mot de passe.
        self.http.headers.update({
            "User-Agent": USER_AGENT,
            "Origin": "https://www.ecoledirecte.com",
            "Referer": "https://www.ecoledirecte.com/",
            "Accept-Language": "fr-FR,fr;q=0.9",
        })

    # ------------------------------------------------------------------ bas niveau
    def _post(self, path: str, body: dict | None = None, auth: bool = False) -> dict:
        h = {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json, text/plain, */*"}
        if self.token:
            h["X-Token"] = self.token
        if self.token_2fa:
            h["2FA-Token"] = self.token_2fa
        if auth:
            if self.gtk:
                h["X-GTK"] = self.gtk
                h["Cookie"] = self.cookies_gtk or f"GTK={self.gtk}"
        sep = "&" if "?" in path else "?"
        url = f"{API}{path}{sep}v={ED_VERSION}"
        # Exactement comme le site : « data= » suivi du JSON tel quel (accents en UTF-8),
        # SANS encodage d'URL. C'est l'encodage d'URL qui faisait refuser l'identifiant.
        data = ("data=" + json.dumps(body or {}, ensure_ascii=False)).encode("utf-8")
        r = self.http.post(url, data=data, headers=h, timeout=30)
        try:
            payload = r.json()
        except ValueError:
            raise EDError(f"Réponse illisible d'École Directe (HTTP {r.status_code}).", r.status_code)
        hdr = {k.lower(): v for k, v in r.headers.items()}
        if hdr.get("x-token"):
            self.token = hdr["x-token"]
        elif payload.get("token"):
            self.token = payload["token"]
        if hdr.get("2fa-token"):
            self.token_2fa = hdr["2fa-token"]
        if DEBUG:
            print(f"[debug] {path.split('?')[0]} -> HTTP {r.status_code}, code {payload.get('code')}, "
                  f"message « {payload.get('message', '')} », GTK {'oui' if self.gtk else 'non'}")
        return payload

    def _recuperer_gtk(self) -> None:
        """École Directe donne 2 cookies (dont GTK) avant chaque connexion.

        Il faut renvoyer le GTK dans l'en-tête X-GTK ET les 2 cookies dans l'en-tête Cookie,
        sinon elle répond « Identifiant et/ou mot de passe invalide ! » même si tout est juste.
        """
        try:
            r = self.http.get(f"{API}/login.awp", params={"gtk": "1", "v": ED_VERSION}, timeout=30)
        except requests.RequestException as e:
            raise EDError(f"École Directe ne répond pas ({e}).")
        cookies: dict[str, str] = {}
        for nom, valeur in getattr(r, "cookies", {}).items():
            cookies[nom] = valeur
        brut = r.headers.get("set-cookie", "") or ""
        for m in re.finditer(r"(?:^|,\s*)([A-Za-z0-9_.\-]+)=([^;,]*)", brut):
            cookies.setdefault(m.group(1), m.group(2))
        self.gtk = cookies.get("GTK")
        self.cookies_gtk = "; ".join(f"{k}={v}" for k, v in cookies.items())
        if DEBUG:
            print(f"[debug] GTK -> HTTP {r.status_code}, cookie GTK {'reçu' if self.gtk else 'ABSENT'}, "
                  f"{len(cookies)} cookie(s) : {', '.join(cookies)}")

    def _verifier(self, rep: dict) -> None:
        code, msg = rep.get("code"), rep.get("message") or ""
        if code == 200:
            return
        if code == 250:
            raise QuestionDeSecuriteDemandee()
        if code == 505:
            raise MauvaisIdentifiants(f"Identifiant ou mot de passe refusé (code 505 : « {msg} »).", code, msg)
        if code == 517:
            raise VersionRefusee(f"École Directe refuse la version de l'appli (code 517 : « {msg} »).", code, msg)
        if code == 202:
            raise EDError("École Directe demande de personnaliser ton identifiant/mot de passe : "
                          "connecte-toi une fois sur le site d'École Directe pour le faire.", code, msg)
        if code == 240:
            raise EDError("École Directe demande d'accepter la charte d'utilisation : "
                          "connecte-toi une fois sur le site d'École Directe pour l'accepter.", code, msg)
        raise EDError(f"Connexion refusée (code {code} : « {msg} »).", code, msg)

    # ------------------------------------------------------------------ connexion
    def _corps_login(self, motdepasse: str) -> dict:
        corps = {"identifiant": self.identifiant, "motdepasse": motdepasse, "isReLogin": False,
                 "uuid": "", "fa": []}
        if self.cn and self.cv:
            corps.update({"cn": self.cn, "cv": self.cv, "fa": [{"cn": self.cn, "cv": self.cv, "uniq": False}]})
        return corps

    def login(self, motdepasse: str) -> Compte:
        self._recuperer_gtk()  # un GTK tout neuf avant CHAQUE connexion, comme le site
        rep = self._post("/login.awp", self._corps_login(motdepasse), auth=True)
        self._verifier(rep)
        comptes = (rep.get("data") or {}).get("accounts") or []
        eleves = [c for c in comptes if c.get("typeCompte") == "E"] or comptes
        if not eleves:
            raise EDError("Aucun compte élève trouvé.")
        c = eleves[0]
        self.compte = Compte(id=int(c["id"]), prenom=c.get("prenom", ""),
                             type_compte=c.get("typeCompte", "E"), access_token=c.get("accessToken", ""))
        return self.compte

    def question_de_securite(self) -> tuple[str, list[str]]:
        rep = self._post("/connexion/doubleauth.awp?verbe=get", {}, auth=True)
        data = rep.get("data") or {}
        question = b64decode_txt(data.get("question", ""))
        self._propositions = list(data.get("propositions", []))
        if not question or not self._propositions:
            raise EDError(f"Impossible de récupérer la question (code {rep.get('code')} : « {rep.get('message', '')} »).")
        return question, [b64decode_txt(p) for p in self._propositions]

    def repondre(self, numero: int, motdepasse: str) -> tuple[str, str]:
        """numero : position (0, 1, 2…) de la bonne réponse. Termine aussi la connexion."""
        rep = self._post("/connexion/doubleauth.awp?verbe=post", {"choix": self._propositions[numero]}, auth=True)
        data = rep.get("data") or {}
        if rep.get("code") != 200 or not data.get("cn"):
            raise EDError(f"Mauvaise réponse à la question de vérification (code {rep.get('code')}).")
        self.cn, self.cv = data["cn"], data["cv"]
        self.login(motdepasse)  # même session, comme l'appli officielle
        return self.cn, self.cv

    # ------------------------------------------------------------------ cahier de texte
    def devoirs_a_venir(self) -> dict[str, list[dict]]:
        """{'2026-12-17': [{idDevoir, matiere, interrogation, effectue, donneLe, ...}], ...}"""
        rep = self._post(f"/Eleves/{self.compte.id}/cahierdetexte.awp?verbe=get", {})
        if rep.get("code") != 200:
            raise EDError(f"Cahier de texte indisponible (code {rep.get('code')}).")
        return rep.get("data") or {}

    def jour(self, date: str) -> list[dict]:
        """Détail d'un jour : devoirs (aFaire) et contenu des séances."""
        rep = self._post(f"/Eleves/{self.compte.id}/cahierdetexte/{date}.awp?verbe=get", {})
        if rep.get("code") != 200:
            raise EDError(f"Cahier de texte du {date} indisponible (code {rep.get('code')}).")
        return (rep.get("data") or {}).get("matieres") or []
