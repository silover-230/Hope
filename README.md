# 🌈 Hope

Hope lit ton cahier de texte École Directe toutes les heures (depuis ton Mac) et range ton travail dans un
**emploi du temps de la semaine** :
- ✏️ chaque **devoir** est placé dans un créneau **avant** le jour où il est à rendre
  (2 jours avant si possible), pas le jour même. Ce jour-là, tu vois juste « 📤 à rendre » ;
- 📚 chaque **éval** devient plusieurs séances de révision réparties sur les jours d'avant
  (une par jour, puis deux quand ça approche, et une révision finale la veille) ;
- les créneaux commencent après tes cours, ton trajet et ta pause, et Hope évite de dépasser
  100 min de travail par soir.

Il t'envoie aussi une notif sur ton iPhone et te relance toutes les 30 min jusqu'à ce que tu
commences.

## Comment ça marche

```
Ton Mac (toutes les heures, 7h-22h, quand il est allumé)
  └─ hope/mac.py ──► vrai site École Directe, depuis ta connexion de maison
        └─ cahier.enc.json (CHIFFRÉ avec ton code Hope) ──► ton dépôt GitHub
GitHub Actions (toutes les 30 min, même Mac éteint)
  └─ hope/sync.py ──► plans de révision, « Ma semaine », notifs + relances ntfy ──► ton iPhone
GitHub Pages
  └─ index.html : le site Hope, qui déchiffre tes données sur ton téléphone
```

Pourquoi le Mac ? École Directe refuse les connexions qui viennent de serveurs (comme ceux de
GitHub) : elle répond « mot de passe invalide » même avec le bon. Depuis ta connexion de maison,
ça marche. Ton Mac lit donc le cahier de texte, et GitHub fait tout le reste.

Le dépôt est public, sinon GitHub Pages n'est pas gratuit. C'est pour ça que tout est chiffré :
sans ton code Hope, personne ne peut lire tes devoirs. Ton mot de passe École Directe, lui,
ne quitte jamais ton Mac : il est rangé dans le **trousseau** de macOS.

---

## Installation (environ 15 minutes, une seule fois)

### Étape 1 : la clé GitHub
Elle permet à ton Mac d'envoyer ton cahier de texte dans ton dépôt Hope, et **seulement** dans lui.
1. Ouvre **github.com/settings/personal-access-tokens/new**
2. **Token name** : `Hope` · **Expiration** : la plus longue possible (tu la renouvelleras dans un an)
3. **Repository access** : *Only select repositories* → choisis **Hope**
4. **Permissions → Repository permissions**, mets sur **Read and write** :
   **Actions**, **Contents**, **Pages** et **Secrets**
5. En bas : **Generate token**, puis **copie** la clé (elle commence par `github_pat_`).
   Garde la page ouverte : GitHub ne la remontrera plus.

### Étape 2 : une commande dans le Terminal
Ouvre le **Terminal** (Cmd + Espace → « Terminal »), colle cette ligne, puis **Entrée** :
```
curl -fsSL https://raw.githubusercontent.com/silover-230/Hope/main/installer.sh | bash
```
Le programme te demande, dans l'ordre :
1. ta **clé GitHub** (colle-la, elle ne s'affiche pas) ;
2. ton **identifiant** École Directe (avec l'accent) et ton **mot de passe** (affiché pour que tu
   le relises) ;
3. la **question de vérification**, si École Directe la pose (tape le numéro) ;
4. ton **code Hope** : c'est lui que tu taperas sur ton téléphone pour ouvrir Hope.

Il fait ensuite tout seul : il range tes secrets dans le trousseau, crée le secret GitHub,
active le site, envoie ton cahier de texte et programme le lancement automatique.

### Étape 3 : les notifs sur ton iPhone
1. Installe l'appli gratuite **ntfy** depuis l'App Store.
2. **+** → tape le sujet affiché à la fin de l'installation (il commence par `hope-`) → **Subscribe**.
3. Autorise les notifications.

Garde ce nom de sujet secret : n'importe qui qui le connaît pourrait lire tes notifs.

### Étape 4 : le site sur ton iPhone
1. Ouvre **https://silover-230.github.io/Hope/** dans Safari (attends 2-3 minutes après
   l'installation, le temps que GitHub prépare tout), puis tape ton code Hope.
2. **Partager → Sur l'écran d'accueil** : Hope devient une icône arc-en-ciel 🌈

### Étape 5 (facultative) : brancher ton emploi du temps
« Ma semaine » affiche alors ta journée entière (cours, trajets, repas…) et Hope range ton
travail **dans tes créneaux « Devoirs »**. Un jour mis en **« Jour vide »** dans ton emploi du
temps (journée prise) ne reçoit aucun travail : Hope le déplace sur un autre jour, avant la
date de rendu. Ton emploi du temps se trouve aussi **dans Hope**, onglet **« Emploi du temps »** : tu
le modifies là, et « Ma semaine » suit tout de suite. Pour que les notifs suivent aussi (même Mac
éteint), dans le Terminal :
```
cd ~/Hope && .venv/bin/python -m hope.mac edt
```
Donne l'adresse mail et le mot de passe **de ton appli emploi du temps**. Ils vont dans le
trousseau du Mac et dans le secret GitHub (chiffré), pour que Hope puisse lire ton emploi du
temps même Mac éteint.

À savoir : ton appli ne garde les « Jour vide » que pour la **semaine en cours**. Pour les
semaines suivantes, Hope suppose que paire et impaire alternent.

### Mettre Hope à jour sur ton Mac
Quand Claude a amélioré Hope, une ligne suffit (tes réglages et tes secrets ne bougent pas) :
```
curl -fsSL https://github.com/silover-230/Hope/archive/refs/heads/main.zip -o /tmp/h.zip && unzip -oq /tmp/h.zip -d /tmp && cp -R /tmp/Hope-main/. ~/Hope/
```

### Et après ?
Rien ! Tant que ton Mac est allumé, Hope relit ton cahier de texte toutes les heures (7h-22h).
Si ton Mac reste éteint plus de 2 jours, Hope te le dit gentiment sur ton téléphone.
Pour voir où il en est : `cd ~/Hope && .venv/bin/python -m hope.mac etat`

## La fiche de révision par IA (facultatif)

**Sans clé IA**, Hope marche quand même : le plan est général (« relis ton cours », « quiz »…).
Le bouton **✨ Fiche avec Claude** copie tout ce que dit ton cahier de texte. Tu n'as plus
qu'à le coller dans une conversation avec Claude.

**Avec une clé IA**, Hope écrit lui-même une fiche (notions, exemples, à retenir, quiz) et
rend chaque bloc du plan concret.
- Il faut un compte sur console.anthropic.com. **Attention : les conditions d'Anthropic
  demandent d'avoir au moins 18 ans**, et il faut ajouter des crédits avec une carte bancaire
  (c'est payant à l'usage).
- Crée une clé API, puis ajoute un 2e secret : Name `ANTHROPIC_API_KEY`, Secret = la clé.
- La fiche se base sur ton cahier de texte, pas sur ton vrai cours : **vérifie-la toujours avec
  ton cours**.

---

## Régler Hope : `config.json`
- `debut_devoirs` : l'heure où tu peux commencer, jour par jour. Par défaut, c'est la fin des
  cours + 20 min de trajet + 1 h de pause.
- `minutes_par_bloc` (25), `jours_d_avance` (7) : durée des séances et nombre de jours de
  révision avant une éval.
- `minutes_par_devoir` (25), `devoirs_jours_avant` (2) : durée d'un créneau de devoir, et combien
  de jours avant le rendu Hope essaie de le placer.
- `minutes_max_par_soir` (100) : au-delà, Hope décale les devoirs sur un autre soir.
- `minutes_entre_relances` (30), `relances_max` (6), `fin_des_rappels` (21:30).

Modifie le fichier directement sur GitHub (crayon ✏️ → Commit changes). Les réglages
s'appliquent aux **nouvelles** évals.

## Comment Hope repère une éval
1. Ton prof a coché « interrogation » dans École Directe : Hope affiche le badge « notée par ton prof ».
2. Sinon, Hope cherche les mots *évaluation, éval, contrôle, interro, DS, DST, devoir surveillé,
   test, bac blanc…* dans le devoir : badge « repérée dans le texte ».

Si un prof annonce une éval seulement à l'oral, Hope ne peut pas la voir 😉

---

## Si ça bloque
| Ce que tu vois | Quoi faire |
|---|---|
| Notif « redemande la question de vérification » | Sur ton Mac, dans le Terminal : `cd ~/Hope && .venv/bin/python -m hope.mac installer` |
| Notif « refuse ton mot de passe » | Tu as changé de mot de passe ? Même commande que ci-dessus. |
| Notif « Ton Mac n'a pas envoyé ton cahier » | Allume ton Mac un moment (connecté à internet). |
| Rien ne bouge | Dans le Terminal : `cd ~/Hope && .venv/bin/python -m hope.mac etat` et envoie le résultat à Claude. |
| La clé GitHub a expiré (au bout d'un an) | Recrée-la (étape 1) et relance la commande de l'étape 2. |

## À savoir (honnêtement)
- École Directe n'a **pas d'API officielle**. Hope se connecte au vrai site avec un navigateur
  invisible, depuis ton Mac. Si École Directe change son site, Hope peut casser jusqu'à ce qu'on
  le mette à jour.
- Hope ne lit ton cahier de texte que quand ton Mac est **allumé** (et réveillé). Le reste
  (plans, notifs, relances) continue Mac éteint, avec les dernières infos reçues.
- Les lancements programmés de GitHub peuvent avoir quelques minutes de retard.
- Les cases que tu coches dans Hope restent sur **ton** téléphone (elles ne remontent pas dans
  École Directe).

## Tester sans École Directe
```
python -m tests.test_hope        # plans, notifs, relances (faux cahier de texte)
python -m tests.test_navigateur  # connexion par le navigateur (faux site École Directe)
python -m tests.test_mac         # version Mac de bout en bout (faux site + faux GitHub)
```
