"""Faux SITE École Directe (page de connexion + API) servi à Chromium par Playwright.

Il imite le comportement observé : cookie GTK, question de vérification avec
« Se souvenir de cet appareil », jetons X-Token / 2FA-Token dans les en-têtes, et
surtout un anti-robots : sans le cookie posé par la vraie page, le serveur répond
« Mot de passe invalide ! » même avec le bon mot de passe.
"""
import base64
import json
from datetime import date

from tests.faux_ecoledirecte import FauxED

MDP = "Lune.de.Mars"
IDENTIFIANT = "Siloé Duprat"


def b64(t: str) -> str:
    return base64.b64encode(t.encode("utf-8")).decode()


PAGE_LOGIN = r"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Connexion - EcoleDirecte</title></head>
<body><form id="f"><input placeholder="Identifiant" id="u"><input placeholder="Mot de passe" type="password" id="p">
<button type="submit" id="go">Connexion</button></form><div id="modal"></div>
<script>
const API = 'https://api.ecoledirecte.com/v3', V = 'v=4.104.7';
const dec = s => decodeURIComponent(escape(atob(s)));
async function post(path, obj, extra = {}) {
  const r = await fetch(API + path + (path.includes('?') ? '&' : '?') + V, {method: 'POST', credentials: 'include',
    headers: {'Content-Type': 'application/x-www-form-urlencoded', ...extra}, body: 'data=' + JSON.stringify(obj)});
  window.tok = r.headers.get('x-token') || window.tok; window.tok2 = r.headers.get('2fa-token') || window.tok2;
  return r.json();
}
async function login() {
  await fetch(API + '/login.awp?gtk=1&' + V, {credentials: 'include'});
  const fa = JSON.parse(localStorage.getItem('fa') || '[]');
  const corps = {identifiant: u.value, motdepasse: p.value, isReLogin: false, uuid: '', fa};
  if (fa[0]) Object.assign(corps, {cn: fa[0].cn, cv: fa[0].cv});
  const r = await post('/login.awp', corps, window.tok2 ? {'2FA-Token': window.tok2} : {});
  if (r.code === 250) { const q = await post('/connexion/doubleauth.awp?verbe=get', {}, {'2FA-Token': window.tok2}); montrer(q.data); }
  else if (r.code === 200) { history.pushState({}, '', '/Eleves/' + r.data.accounts[0].id); document.title = 'Accueil élève'; }
}
function montrer(d) {
  modal.innerHTML = '<form><h3>' + dec(d.question) + '</h3>' + d.propositions.map((x, i) =>
    `<div class="form-check"><input type="radio" formcontrolname="reponse" name="reponse" id="r${i}" value="${x}"><label for="r${i}">${dec(x)}</label></div>`).join('')
    + '<input type="checkbox" id="saveAppareil" formcontrolname="saveAppareil"><label for="saveAppareil">Se souvenir de cet appareil</label>'
    + '<button type="button" id="envoyer"> Envoyer ma réponse </button></form>';
  envoyer.onclick = async () => {
    const v = document.querySelector('input[name=reponse]:checked').value;
    const r = await post('/connexion/doubleauth.awp?verbe=post', {choix: v}, {'2FA-Token': window.tok2});
    if (r.code === 200) { if (saveAppareil.checked) localStorage.setItem('fa', JSON.stringify([{cn: r.data.cn, cv: r.data.cv, uniq: false}])); modal.innerHTML = ''; await login(); }
  };
}
f.onsubmit = e => { e.preventDefault(); login(); };
</script></body></html>"""


class FauxSite:
    def __init__(self, aujourd_hui: date):
        self.ed = FauxED(aujourd_hui)   # réutilise le faux cahier de texte
        self.journal = []

    def brancher(self, context) -> None:
        context.route("https://www.ecoledirecte.com/**", self._site)
        context.route("https://api.ecoledirecte.com/**", self._api)

    def _site(self, route):
        # la vraie page pose un cookie anti-robots sur tout ecoledirecte.com
        route.fulfill(status=200, content_type="text/html; charset=utf-8", body=PAGE_LOGIN,
                      headers={"Set-Cookie": "bm_ok=1; Domain=.ecoledirecte.com; Path=/; Secure; SameSite=None"})

    def _cors(self, extra=None):
        h = {"Access-Control-Allow-Origin": "https://www.ecoledirecte.com", "Access-Control-Allow-Credentials": "true",
             "Access-Control-Allow-Headers": "content-type, x-token, 2fa-token, x-gtk",
             "Access-Control-Expose-Headers": "x-token, 2fa-token, code", "Content-Type": "application/json"}
        h.update(extra or {})
        return h

    def _json(self, route, payload, extra=None):
        route.fulfill(status=200, headers=self._cors(extra), body=json.dumps(payload))

    def _api(self, route):
        req = route.request
        url, cookies = req.url, req.headers.get("cookie", "")
        self.journal.append((req.method, url.split("?")[0]))
        if req.method == "OPTIONS":
            return route.fulfill(status=204, headers=self._cors())
        if "login.awp" in url and "gtk=1" in url:
            return route.fulfill(status=200, headers=self._cors({"Set-Cookie": "GTK=gtk123; Path=/; Secure; SameSite=None"}), body="{}")
        corps = json.loads((req.post_data or "data={}")[5:])
        h = {k.lower(): v for k, v in req.headers.items()}
        if url.split("?")[0].endswith("/login.awp"):
            if "bm_ok=1" not in cookies or "GTK=gtk123" not in cookies:
                return self._json(route, {"code": 505, "message": "Mot de passe invalide !"}, {"code": "505"})
            if corps.get("identifiant") != IDENTIFIANT or corps.get("motdepasse") != MDP:
                return self._json(route, {"code": 505, "message": "Mot de passe invalide !"}, {"code": "505"})
            if not any(f.get("cn") == "CN-ok" for f in corps.get("fa", [])):
                return self._json(route, {"code": 250, "message": "Identifiant et/ou mot de passe invalide !"},
                                  {"code": "250", "2fa-token": "tok2fa"})
            return self._json(route, {"code": 200, "data": {"accounts": [{"id": 4242, "typeCompte": "E", "prenom": "Siloé"}]}},
                              {"code": "200", "x-token": "tokOK"})
        if "doubleauth" in url:
            assert h.get("2fa-token") == "tok2fa", h
            if "verbe=get" in url:
                return self._json(route, {"code": 200, "data": {"question": b64("Quel est le nom de ton professeur principal ?"),
                                  "propositions": [b64("M. MARTIN"), b64("Mme DURAND"), b64("M. LEROY")]}})
            if base64.b64decode(corps["choix"]).decode() == "Mme DURAND":
                return self._json(route, {"code": 200, "data": {"cn": "CN-ok", "cv": "CV-ok"}})
            return self._json(route, {"code": 505, "data": {}})
        # cahier de texte : il faut le jeton
        if h.get("x-token") != "tokOK":
            return self._json(route, {"code": 525, "message": "Token invalide !"})
        if url.split("?")[0].endswith("/cahierdetexte.awp"):
            return self._json(route, {"code": 200, "data": self.ed.a_venir})
        if "/cahierdetexte/" in url:
            jour = url.split("/cahierdetexte/")[1][:10]
            matieres = []
            for d in self.ed.a_venir.get(jour, []):
                matieres.append({"id": d["idDevoir"], "matiere": d["matiere"],
                                 "aFaire": {"contenu": b64(self.ed.contenus[d["idDevoir"]]), "documents": []}})
            if jour < self.ed.today.isoformat():
                for mat, txt in self.ed.seances.items():
                    matieres.append({"id": 0, "matiere": mat, "contenuDeSeance": {"contenu": b64(txt)}})
            return self._json(route, {"code": 200, "data": {"matieres": matieres}})
        return self._json(route, {"code": 404})
