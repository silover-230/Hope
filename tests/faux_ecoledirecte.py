"""Faux École Directe pour tester Hope sans vrai compte (aucune connexion réseau)."""
import base64
import json
import urllib.parse
from datetime import date, timedelta

from hope import ed_client


def b64(t):
    return base64.b64encode(t.encode()).decode()


class FausseReponse:
    def __init__(self, payload, headers=None, cookies=None):
        if payload.get("token") == "" and payload.get("code") == 200:
            headers = {**(headers or {}), "X-Token": "tokOK"}
        self._p = payload
        from requests.structures import CaseInsensitiveDict
        self.headers = CaseInsensitiveDict(headers or {})
        self.cookies = cookies or {}
        self.status_code = 200

    def json(self):
        return self._p


class FauxED:
    """Simule un compte avec question de vérification + cahier de texte."""

    def __init__(self, aujourd_hui: date):
        self.headers = {}
        self.cookies = {}
        self.today = aujourd_hui
        self.journal = []
        d = lambda n: (aujourd_hui + timedelta(days=n)).isoformat()
        self.a_venir = {
            d(1): [{"idDevoir": 11, "matiere": "MATHEMATIQUES", "interrogation": False, "effectue": False, "donneLe": d(-2)},
                   {"idDevoir": 12, "matiere": "ANGLAIS LV1", "interrogation": False, "effectue": True, "donneLe": d(-3)}],
            d(3): [{"idDevoir": 13, "matiere": "PHYSIQUE-CHIMIE", "interrogation": False, "effectue": False, "donneLe": d(-1)}],
            d(6): [{"idDevoir": 14, "matiere": "MATHEMATIQUES", "interrogation": True, "effectue": False, "donneLe": d(-1)}],
            d(12): [{"idDevoir": 15, "matiere": "FRANCAIS", "interrogation": True, "effectue": False, "donneLe": d(0)},
                    {"idDevoir": 16, "matiere": "PORTUGAIS LV2", "interrogation": False, "effectue": False, "donneLe": d(0)}],
        }
        self.contenus = {
            11: "<p>Exercices 12 et 15 p. 84</p>",
            12: "<p>Learn the vocabulary list (unit 3)</p>",
            13: "<p>Contr&ocirc;le sur les calculs d'&eacute;chelle et les conversions d'unit&eacute;s</p>",
            14: "<p>Évaluation : développer et factoriser (identités remarquables)</p>",
            15: "<p>Évaluation sur la séquence 3 : le roman au XIXe siècle</p>",
            16: "<p>Réviser les nombres de 1 à 100</p>",
        }
        self.seances = {
            "MATHEMATIQUES": "<p>Cours : double distributivité, identités remarquables (a+b)², (a-b)², (a+b)(a-b). Factorisation par un facteur commun.</p>",
            "FRANCAIS": "<p>Lecture analytique : incipit du Père Goriot (Balzac). Le réalisme.</p>",
            "PHYSIQUE-CHIMIE": "<p>Échelles : 1/50, conversions cm-m. Exercices sur plans.</p>",
        }

    def get(self, url, params=None, timeout=None):
        self.journal.append(("GET", url))
        return FausseReponse({}, headers={"Set-Cookie": "ED_LB=srv7; path=/, GTK=gtk123; path=/; HttpOnly"},
                             cookies={"ED_LB": "srv7", "GTK": "gtk123"})

    def post(self, url, params=None, data=None, headers=None, timeout=None):
        assert isinstance(data, bytes) and data.startswith(b"data={"), data[:20]  # JSON brut, comme le site
        assert self.headers.get("Origin") == "https://www.ecoledirecte.com" and self.headers.get("Referer"), self.headers
        corps = json.loads(data[5:].decode("utf-8"))
        self.journal.append(("POST", url, corps))
        assert "v=" in url, url
        url = url.split("&v=")[0].split("?v=")[0]
        if url.endswith("/login.awp"):
            assert headers.get("X-GTK") == "gtk123" and "GTK=gtk123" in headers.get("Cookie", "") \
                and "ED_LB=srv7" in headers.get("Cookie", ""), headers   # les 2 cookies, pas seulement GTK
            if corps.get("motdepasse") != "MonMotDePasse&+é":
                return FausseReponse({"code": 505, "message": "Mot de passe invalide"})
            if corps.get("cn") != "CN-ok" or corps.get("cv") != "CV-ok":
                return FausseReponse({"code": 250, "token": ""}, headers={"2FA-Token": "tok2fa", "X-Token": "x250"})
            return FausseReponse({"code": 200, "token": "", "data": {"accounts": [
                {"id": 4242, "typeCompte": "E", "prenom": "Siloé", "accessToken": "acc"}]}})
        if "doubleauth.awp?verbe=get" in url:
            assert headers.get("2FA-Token") == "tok2fa" and headers.get("X-GTK") == "gtk123", headers
            return FausseReponse({"code": 200, "token": "tok2fa", "data": {
                "question": b64("Quel est le nom de ton professeur principal ?"),
                "propositions": [b64("M. MARTIN"), b64("Mme DURAND"), b64("M. LEROY")]}})
        if "doubleauth.awp?verbe=post" in url:
            if base64.b64decode(corps["choix"]).decode() == "Mme DURAND":
                return FausseReponse({"code": 200, "token": "tok2fa", "data": {"cn": "CN-ok", "cv": "CV-ok"}})
            return FausseReponse({"code": 505, "data": {}})
        assert headers.get("X-Token") == "tokOK", headers
        if url.endswith("/cahierdetexte.awp?verbe=get"):
            return FausseReponse({"code": 200, "token": "tokOK", "data": self.a_venir})
        if "/cahierdetexte/" in url:
            jour = url.split("/cahierdetexte/")[1][:10]
            matieres = []
            for h in self.a_venir.get(jour, []):
                matieres.append({"id": h["idDevoir"], "matiere": h["matiere"],
                                 "aFaire": {"contenu": b64(self.contenus[h["idDevoir"]]), "documents": []}})
            if jour < self.today.isoformat():
                for mat, txt in self.seances.items():
                    matieres.append({"id": 0, "matiere": mat, "contenuDeSeance": {"contenu": b64(txt)}})
            return FausseReponse({"code": 200, "token": "tokOK", "data": {"matieres": matieres}})
        raise AssertionError(url)


def brancher(faux: FauxED):
    """Remplace la session HTTP d'École Directe par le faux serveur."""
    vrai_init = ed_client.EcoleDirecte.__init__

    def init(self, *a, **k):
        k["http"] = faux
        vrai_init(self, *a, **k)

    ed_client.EcoleDirecte.__init__ = init
