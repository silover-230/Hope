# 🌈 Hope

Hope lit ton cahier de texte École Directe toutes les heures et range ton travail dans un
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
GitHub Actions (toutes les 30 min)
  └─ hope/sync.py ──► navigateur invisible ──► vrai site École Directe : devoirs + évals
        ├─ plan de révision (+ fiche si tu as une clé IA)
        ├─ data.enc.json  (tes données, CHIFFRÉES avec ton code Hope)
        └─ notifs ntfy ──► ton iPhone
GitHub Pages
  └─ index.html : le site Hope, qui déchiffre tes données sur ton téléphone
```

Le dépôt est public, sinon GitHub Pages n'est pas gratuit. C'est pour ça que tes devoirs sont
chiffrés : sans ton code Hope, personne ne peut les lire.

---

## Installation (environ 20 minutes)

### Étape 1 : créer le dépôt
1. Sur GitHub : **New repository**, nom `hope`, coche **Public**, puis **Create repository**.
2. Mets tous les fichiers de ce dossier dans le dépôt, y compris le dossier caché
   `.github/workflows/hope.yml`. Si tu glisses les fichiers sur le site de GitHub et que ce
   dossier n'apparaît pas, crée-le à la main : **Add file → Create new file**, tape
   `.github/workflows/hope.yml` comme nom, puis colle le contenu du fichier.
3. **Settings → Pages** : Source = *Deploy from a branch*, Branch = `main`, dossier `/ (root)`, puis **Save**.

### Étape 2 : la première connexion (la fameuse question de vérification)
C'est toi qui la fais, une seule fois, dans un terminal en ligne fourni par GitHub :
1. Dans ton dépôt : bouton vert **Code → onglet Codespaces → Create codespace on main**.
2. Quand le terminal apparaît en bas, tape ces 3 lignes, une par une (Entrée après chacune) :
   ```
   pip install -r requirements.txt
   python -m playwright install --with-deps chromium
   python premiere_connexion.py
   ```
   La 2e ligne installe le navigateur invisible : elle prend 1 à 2 minutes.
3. Donne ton identifiant (exactement comme sur le site, avec l'accent) et ton mot de passe
   École Directe. Le mot de passe s'affiche en clair pour que tu puisses le relire.
4. Choisis la bonne réponse à la question de vérification, puis invente ton **code Hope**
   (c'est lui que tu taperas sur ton téléphone).
5. Le script enregistre l'« appareil mémorisé » (chiffré) et l'envoie tout seul sur GitHub.
   Il affiche ensuite une longue ligne qui commence par `{"identifiant"` : **copie-la en entier**.
6. Ferme le codespace et supprime-le (github.com/codespaces → … → Delete). Il ne sert plus à rien.

> Pourquoi ça marche alors que ça bloquait avant ? La page de connexion d'École Directe a un
> système anti-robots : un programme qui imite seulement les requêtes se fait répondre
> « mot de passe invalide », même avec le bon. Hope utilise donc un **vrai navigateur**
> (invisible) qui remplit le vrai formulaire. Et grâce à « Se souvenir de cet appareil »,
> la question de vérification n'est plus reposée aux synchros suivantes.

### Étape 3 : le secret
**Settings → Secrets and variables → Actions → New repository secret**
- Name : `HOPE_SECRETS`
- Secret : la longue ligne copiée à l'étape 2

Ton mot de passe est dans ce secret : GitHub le garde chiffré et ne le montre plus jamais,
même à toi. Ne le mets **jamais** dans un fichier du dépôt.

### Étape 4 : les notifs sur ton iPhone
1. Installe l'appli gratuite **ntfy** depuis l'App Store.
2. **+** → tape le sujet affiché à la fin de l'étape 2 (il commence par `hope-`) → **Subscribe**.
3. Autorise les notifications.

Garde ce nom de sujet secret : n'importe qui qui le connaît pourrait lire tes notifs.

### Étape 5 : premier lancement
1. Onglet **Actions** → si GitHub demande d'activer les workflows, accepte.
2. Clique sur **Hope** → **Run workflow** → **Run workflow**.
3. Attends 2 à 3 minutes (rond vert ✅). Tu dois recevoir la notif « Hope est prêt ✨ ».
4. Ouvre `https://TON-PSEUDO.github.io/hope/` sur ton iPhone, tape ton code Hope.
5. Dans Safari : **Partager → Sur l'écran d'accueil**. Hope devient une icône arc-en-ciel 🌈

---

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
| Notif « redemande la question de vérification » | Refais l'étape 2, puis remplace le secret `HOPE_SECRETS`. Réutilise le même code Hope et colle ton ancien sujet ntfy quand le script le demande. |
| Notif « refuse l'identifiant ou le mot de passe » | Tu as changé de mot de passe ? Refais l'étape 2. |
| Lancement rouge ❌ dans Actions | Clique dessus : en bas de la page, **Artifacts → capture-ecole-directe** montre ce que voyait le navigateur invisible. Envoie-la à Claude. |
| Le site dit « pas encore fait sa première synchro » | Onglet Actions : regarde si le dernier lancement est rouge, et clique dessus pour lire l'erreur. |
| Plus aucune synchro après un long moment | GitHub coupe les tâches automatiques d'un dépôt public après 60 jours sans activité. Onglet Actions → Hope → **Enable workflow**. |
| Le push échoue (erreur 403) | **Settings → Actions → General → Workflow permissions** : *Read and write permissions*. |

## À savoir (honnêtement)
- École Directe n'a **pas d'API officielle**. Hope imite l'appli mobile, comme Papillon ou
  PyDirecte. Si École Directe change quelque chose, Hope peut casser jusqu'à ce qu'on le mette
  à jour.
- Les lancements programmés de GitHub peuvent avoir quelques minutes de retard.
- Les cases que tu coches dans Hope restent sur **ton** téléphone (elles ne remontent pas dans
  École Directe).

## Tester sans École Directe
```
python -m tests.test_hope
```
Ça lance Hope sur un faux cahier de texte et vérifie la question de vérification, les plans,
les notifs, les relances et les erreurs.
