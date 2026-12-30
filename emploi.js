/* =====================================================================
   Emploi du temps, intégré à Hope.
   Mêmes données que ton appli « Mon emploi du temps » (même mémoire : clé
   emploi-du-temps-v1, et même compte en ligne), donc les deux restent d'accord,
   et Differents aussi. Seul l'habillage change : celui de Hope.
   ===================================================================== */
(function () {
  "use strict";
  const KEY = "emploi-du-temps-v1";
  const ATTENTE = "hope-edt-attente";          // modif pas encore envoyée en ligne
  const ATTENTE_T = "hope-edt-attente-t";      // … et quand elle a été faite (pour savoir qui est le plus récent)
  const SAUVEGARDE = "hope-edt-sauvegarde";    // la version mise de côté quand deux versions se croisent (jamais perdue)
  const HISTORIQUE = "hope-edt-historique";    // les 10 dernières versions de cet appareil (filet de sécurité)
  function garderVersion(txt, pourquoi) {
    if (!txt) return;
    try {
      const h = JSON.parse(localStorage.getItem(HISTORIQUE) || "[]");
      if (h[0] && h[0].valeur === txt) return;
      h.unshift({t: Date.now(), pourquoi, valeur: txt});
      localStorage.setItem(HISTORIQUE, JSON.stringify(h.slice(0, 10)));
    } catch (e) {
      try { const h = JSON.parse(localStorage.getItem(HISTORIQUE) || "[]"); localStorage.setItem(HISTORIQUE, JSON.stringify(h.slice(0, 3))); } catch (e2) {}
    }
  }
  const SUPABASE_URL = "https://jwrgbjflioysmttcgudf.supabase.co";
  const SUPABASE_CLE = "sb_publishable_v52joOn5zmgYV3bBkunY1g_7rYqDDa-";

  const NAMES = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"];
  const WEEKS = [["paire", "Semaine paire"], ["impaire", "Semaine impaire"], ["vide", "Jour vide"],
                 ["manque", "Jour de cours manqué"], ["vac", "Jour de vacances"]];
  // [type, nom, couleur dans Hope]
  const PALETTE = [["c", "Cours", "#ffb8cc"], ["v", "Devoirs", "#ffd84d"], ["r", "Repas", "#ffc896"],
                   ["f", "Temps libre", "#d6f0c4"], ["a", "Activité", "#cbdcff"], ["o", "Routine", "#e3d2f5"],
                   ["s", "Sport", "#b8ecd9"]];
  const COULEUR = Object.fromEntries(PALETTE.map(p => [p[0], p[2]]));
  COULEUR.t = "#f1ece3"; COULEUR.d = "#3b2a33";
  const NOM_TYPE = Object.fromEntries(PALETTE.map(p => [p[0], p[1]]));
  NOM_TYPE.t = "Trajet"; NOM_TYPE.d = "Dodo";

  // ----- données de départ (les mêmes que dans ton appli) : [début, fin, type, nom, détail, fixe]
  const PAIRE = [
    [["7:20","7:41","t","Trajet","Maison → tram → lycée"],["8:00","16:30","c","Cours","Dernier cours : portugais"],["16:30","16:50","t","Trajet","Retour à la maison"],["16:50","17:30","f","Temps libre","Pause"],["17:30","19:00","v","Devoirs","Puis relire les cours de demain"],["19:00","19:30","f","Temps libre",""],["19:30","20:00","r","Dîner",""],["20:00","20:30","o","Routine du soir",""]],
    [["7:20","7:41","t","Trajet","Maison → tram → lycée"],["8:00","14:00","c","Cours","Dernier cours : histoire"],["14:00","14:30","t","Trajet","Retour à la maison"],["14:30","15:00","a","Langue des signes","Leçon"],["15:00","16:30","f","Temps libre",""],["16:30","18:00","v","Devoirs","Puis relire les cours de demain"],["18:00","19:30","f","Temps libre",""],["19:30","20:00","r","Dîner","En regardant Chicago Med"],["20:00","20:30","o","Routine du soir",""]],
    [["7:20","7:41","t","Trajet","Maison → tram → lycée"],["8:00","13:00","c","Cours","Dernier cours : histoire"],["13:00","13:30","t","Trajet","Retour à la maison"],["13:30","14:30","f","Temps libre",""],["14:30","15:00","s","Course à pied",""],["15:00","16:30","f","Temps libre",""],["16:30","18:00","v","Devoirs","Puis relire les cours de demain"],["18:00","19:30","f","Temps libre",""],["19:30","20:00","r","Dîner",""],["20:00","20:30","o","Routine du soir",""]],
    [["7:20","7:41","t","Trajet","Maison → tram → lycée"],["8:00","17:30","c","Cours","Dernier cours : création design"],["17:30","18:00","t","Trajet","Retour à la maison"],["18:00","18:30","f","Temps libre",""],["18:30","19:30","v","Devoirs",""],["19:30","20:00","r","Dîner",""],["20:00","20:30","o","Routine du soir",""],["20:30","21:00","v","Devoirs","Suite si possible"]],
    [["7:20","7:41","t","Trajet","Maison → tram → lycée"],["8:00","13:00","c","Cours","Dernier cours : histoire"],["13:00","13:30","t","Trajet","Retour à la maison"],["13:30","16:30","f","Temps libre",""],["16:30","18:00","v","Devoirs","Puis relire les cours de demain"],["18:00","19:30","f","Temps libre",""],["19:30","20:00","r","Dîner",""],["20:00","20:30","o","Routine du soir",""]],
    [["7:20","7:41","t","Trajet","Maison → tram → lycée"],["8:00","12:00","c","Cours","Dernier cours : français"],["12:00","12:20","t","Trajet","Retour à la maison"],["12:20","14:00","r","Déjeuner","Horaire souple"],["14:00","18:00","a","Activité","À remplir"],["18:00","19:30","v","Devoirs","Commencer ceux de lundi"],["19:30","20:00","r","Dîner",""],["20:00","20:30","o","Routine du soir",""]],
    [["8:00","17:00","f","Journée libre",""],["17:00","19:30","v","Devoirs","Continuer ceux de lundi"],["19:30","20:00","r","Dîner",""],["20:00","20:30","o","Routine du soir",""]]
  ];
  const IMPAIRE = PAIRE.slice();
  IMPAIRE[1] = [["7:20","7:41","t","Trajet","Maison → tram → lycée"],["8:00","11:00","c","Cours","Dernier cours : sciences physiques"],["11:00","11:30","t","Trajet","Retour à la maison"],["11:30","12:30","f","Temps libre",""],["12:30","13:30","r","Déjeuner",""],["13:30","14:30","s","Course à pied",""],["14:30","15:00","a","Langue des signes","Leçon"],["15:00","16:30","v","Devoirs","Puis relire les cours de demain"],["16:30","19:30","f","Temps libre",""],["19:30","20:00","r","Dîner","En regardant Chicago Med"],["20:00","20:30","o","Routine du soir",""]];
  const MANQUE = [
    ["8:30","9:00","o","Réveil",""],["9:00","9:30","o","Routine du matin",""],["9:30","11:00","f","Temps libre",""],
    ["11:00","13:00","a","Préparer",""],["13:00","14:00","r","Repas",""],["14:00","17:00","a","Activité","À remplir"],
    ["17:00","18:00","c","Rattrapage des cours manqués","Cours manqués ce jour-là"],["18:00","19:30","v","Devoirs","Devoirs pour le lendemain"],
    ["19:30","20:00","r","Dîner",""],["20:00","20:30","o","Routine du soir",""],["21:30","22:00","a","Appel avec Tristan","",1],["22:30","6:10","d","Dodo","",1]
  ];
  const VAC = [
    ["8:30","9:00","o","Réveil",""],["9:00","9:30","o","Routine du matin",""],["9:30","11:00","f","Temps libre",""],
    ["11:00","13:00","a","Préparer",""],["13:00","14:00","r","Repas",""],["14:00","17:00","a","Activité","À remplir"],
    ["17:00","20:00","v","Devoirs de vacances",""],["20:00","20:30","r","Dîner",""],["20:30","21:00","f","Temps libre",""],
    ["21:00","21:30","o","Routine du soir",""],["22:30","23:00","a","Appel avec Tristan","On s'appelle plus longtemps","1"]
  ];

  // Tes vacances : « debut » = premier jour sans cours, « fin » = jour de la rentrée (modifiables : ⋯ > Mes vacances)
  const VACANCES_DEFAUT = [
    {nom: "Vacances de Noël", debut: "2026-12-17", fin: "2027-01-04"},
    {nom: "Vacances d'hiver", debut: "2027-02-13", fin: "2027-03-01"},
    {nom: "Vacances de printemps", debut: "2027-04-10", fin: "2027-04-26"},
    {nom: "Pont de l'Ascension", debut: "2027-05-05", fin: "2027-05-10"},
    {nom: "Grandes vacances", debut: "2027-07-03", fin: "2027-09-02"}];

  // ----- petits outils
  let uid = 0;
  const newId = () => "i" + Date.now().toString(36) + (++uid) + Math.floor(Math.random() * 1e6).toString(36);
  const toMin = s => { const p = s.split(":").map(Number); return p[0] * 60 + p[1]; };
  const fmt = m => { const h = Math.floor(m / 60), mm = m % 60; return h + "h" + (mm ? String(mm).padStart(2, "0") : ""); };
  const pad = n => String(n).padStart(2, "0");
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const hm = m => { m = Math.min(Math.max(m, 0), 1439); return pad(Math.floor(m / 60)) + ":" + pad(m % 60); };
  const hmToMin = v => { const p = v.split(":"); return Number(p[0]) * 60 + Number(p[1]); };
  const $ = (s, r = document) => r.querySelector(s);

  function seedWeek(rows) {
    return rows.map(day => day.map(r => {
      const s = toMin(r[0]); let d = toMin(r[1]) - s; if (d <= 0) d += 1440;
      return {id: newId(), s, d, k: r[2], l: r[3], det: r[4], ins: false, fixed: !!r[5]};
    }));
  }
  const seedDays = tpl => seedWeek([tpl, tpl, tpl, tpl, tpl, tpl, tpl]);
  const seed = () => ({week: "paire", weeks: {paire: seedWeek(PAIRE), impaire: seedWeek(IMPAIRE), vide: seedDays([]), manque: seedDays(MANQUE), vac: seedDays(VAC)}});
  function load() {
    try { const st = JSON.parse(localStorage.getItem(KEY)); if (st && st.weeks && st.weeks.paire && st.weeks.impaire) return st; } catch (e) {}
    return null;
  }
  let state = load() || seed();
  const isoDe = d => d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
  function dateDuJour(di) { const d = new Date(); d.setDate(d.getDate() - ((d.getDay() + 6) % 7) + di); return d; }
  function vacancesDe(di) {
    const j = isoDe(dateDuJour(di));
    return (Array.isArray(state.vacances) ? state.vacances : VACANCES_DEFAUT).find(v => v && v.debut <= j && j < v.fin) || null;
  }
  // le modèle utilisé ce jour-là : « Jour de vacances » pendant tes vacances, sinon la semaine choisie
  function typeDuJour(di) {
    return vacancesDe(di) && (state.week === "paire" || state.week === "impaire") && state.weeks.vac ? "vac" : state.week;
  }
  function weekKey() {
    const d = new Date(); d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
    return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
  }

  // ----- enregistrer (ici + en ligne) et prévenir le reste de Hope
  // localSeulement : petits rangements automatiques (pas une modif de ta part) -> on ne les envoie pas en ligne,
  // sinon une vieille copie d'un appareil pourrait écraser ce que tu as changé ailleurs
  function save(localSeulement) {
    const wk = weekKey();
    if (state.done) Object.keys(state.done).forEach(k => { if (k.indexOf(wk + "|") !== 0) delete state.done[k]; });
    const txt = JSON.stringify(state);
    if (!localSeulement) garderVersion(localStorage.getItem(KEY), "avant une modif");
    try {
      localStorage.setItem(KEY, txt);
      if (!localSeulement) { localStorage.setItem(ATTENTE, txt); localStorage.setItem(ATTENTE_T, String(Date.now())); }
    } catch (e) { statut("⚠️ Impossible d'enregistrer sur cet appareil", "ko"); }
    if (!localSeulement) envoyer();
    window.dispatchEvent(new Event("hope-edt"));   // « Ma semaine » se met à jour tout de suite
  }

  // ----- compte en ligne (le même que ton appli emploi du temps)
  let client = null, session = null, statutTxt = "", statutCl = "";
  function statut(txt, cl) { statutTxt = txt; statutCl = cl || ""; const el = $("#e-statut"); if (el) { el.textContent = txt; el.className = "e-statut " + statutCl; } }
  async function envoyer() {
    if (!client || !session) return;
    const txt = localStorage.getItem(ATTENTE);
    if (!txt) return;
    try {
      const {error} = await client.from("donnees").upsert([{user_id: session.user.id, cle: KEY, valeur: txt, maj: new Date().toISOString()}],
        {onConflict: "user_id,cle"});
      if (error) throw error;
      if (localStorage.getItem(ATTENTE) === txt) { localStorage.removeItem(ATTENTE); localStorage.removeItem(ATTENTE_T); }
      statut("☁️ Synchronisé", "ok");
    } catch (e) { console.warn(e); statut("📴 Hors ligne : sera envoyé plus tard", "ko"); }
  }
  function mettreDeCote(quoi, valeur, t) {
    try { localStorage.setItem(SAUVEGARDE, JSON.stringify({quoi, valeur, t: t || 0, quand: Date.now()})); } catch (e) {}
  }
  // premiere = juste après « Se connecter » : si cet appareil et ton compte ont deux versions différentes, on te demande
  async function tirer(premiere) {
    if (!client || !session) return;
    try {
      const {data, error} = await client.from("donnees").select("valeur, maj").eq("cle", KEY).maybeSingle();
      if (error) throw error;
      const att = localStorage.getItem(ATTENTE);
      if (att) {
        const tIci = Number(localStorage.getItem(ATTENTE_T)) || 0, tLigne = data && data.maj ? Date.parse(data.maj) : 0;
        if (!(data && data.valeur) || data.valeur === att) { await envoyer(); return; }
        if (premiere) { choisirVersion(att, tIci, data.valeur, tLigne); return; }
        // une modif d'ici attend d'être envoyée : la plus récente des deux gagne, l'autre est mise de côté (jamais perdue)
        if (tIci >= tLigne) { mettreDeCote("compte", data.valeur, tLigne); await envoyer(); rendre(); return; }
        mettreDeCote("appareil", att, tIci);
        localStorage.removeItem(ATTENTE); localStorage.removeItem(ATTENTE_T);
      }
      if (data && data.valeur && data.valeur !== localStorage.getItem(KEY)) {
        const st = JSON.parse(data.valeur);
        if (st && st.weeks && st.weeks.paire) {
          garderVersion(localStorage.getItem(KEY), "remplacée par celle du compte");
          state = st; localStorage.setItem(KEY, data.valeur);
          window.dispatchEvent(new Event("hope-edt")); rendre();
        }
      } else if (!data) { localStorage.setItem(ATTENTE, JSON.stringify(state)); await envoyer(); }
      statut("☁️ Synchronisé", "ok");
    } catch (e) { console.warn(e); statut("📴 Hors ligne pour l'instant", "ko"); }
  }
  async function demarrerCompte() {
    if (client) return;
    if (!window.supabase) { statut("📴 Pas de connexion au compte (hors ligne ?)", "ko"); return; }
    client = window.supabase.createClient(SUPABASE_URL, SUPABASE_CLE);
    const {data} = await client.auth.getSession();
    session = data.session;
    if (!session) { statut("Pas connectée : tes changements restent sur cet appareil", "ko"); rendre(); return; }
    statut("Synchronisation…");
    await tirer();
  }
  window.addEventListener("online", envoyer);
  // la version en ligne est relue quand tu reviens sur Hope (ou le carnet), et toutes les 3 minutes tant que c'est affiché
  document.addEventListener("visibilitychange", () => { if (!document.hidden && session) tirer(); });
  setInterval(() => { if (!document.hidden && session) tirer(); }, 3 * 60e3);
  window.addEventListener("storage", e => {   // ton appli emploi du temps ouverte dans un autre onglet
    if (e.key === KEY) { const st = load(); if (st) { state = st; rendre(); } }
  });

  // ----- règles de ton appli (inchangées)
  function isDone(id) { return !!(state.done && state.done[weekKey() + "|" + id]); }
  const allDone = items => items.length > 0 && items.every(it => isDone(it.id));
  function checkItems(items, on) {
    state.done = state.done || {}; const wk = weekKey();
    items.forEach(it => { const k = wk + "|" + it.id; if (on) state.done[k] = true; else delete state.done[k]; });
    save(); rendre();
  }
  function toggleDone(id) {
    state.done = state.done || {}; const k = weekKey() + "|" + id;
    if (state.done[k]) delete state.done[k]; else state.done[k] = true;
    save(); rendre();
  }
  const layout = items => items.slice().sort((x, y) => (x.s - y.s) || (Number(y.ins) - Number(x.ins)))
    .map(it => ({id: it.id, ds: it.s, de: it.s + it.d, k: it.k, l: it.l, det: it.det, ins: it.ins, d: it.d, fixed: !!it.fixed}));

  function ensureDefaults() {
    let changed = false;
    if (!state.weeks.manque) { state.weeks.manque = seedDays(MANQUE); changed = true; }
    if (!state.weeks.vac) { state.weeks.vac = seedDays(VAC); changed = true; }
    if (!state.weeks.vide) { state.weeks.vide = seedDays([]); changed = true; }
    if (!Array.isArray(state.vacances)) { state.vacances = VACANCES_DEFAUT.map(v => ({...v})); changed = true; }
    Object.keys(state.weeks).forEach(w => (state.weeks[w] || []).forEach(day => (day || []).forEach(it => {
      if (!it.id) { it.id = newId(); changed = true; }   // un créneau sans identifiant ne pourrait ni se cocher ni se déplacer
    })));
    ["paire", "impaire"].forEach(w => {
      for (let di = 0; di < 7; di++) {
        const day = state.weeks[w][di]; const seen = {}, keys = {};
        day.forEach(it => { if (!it.ins) keys[it.l + "|" + it.s] = true; });
        const kept = day.filter(it => {
          const p = String(it.id).split("-")[0];
          if ((p === "tristan" || p === "dodo") && seen[p]) return false;
          if (p === "tristan" || p === "dodo") seen[p] = true;
          const key = it.l + "|" + it.s;
          if (it.ins && keys[key]) return false;
          if (it.ins) keys[key] = true;
          return true;
        });
        if (kept.length !== day.length) { state.weeks[w][di] = kept; changed = true; }
        state.weeks[w][di].forEach(it => {
          const p = String(it.id).split("-")[0];
          if ((p === "tristan" || p === "dodo") && !it.fixed) { it.fixed = true; changed = true; }
        });
        if (!state.dfl) {
          if (!seen.tristan) state.weeks[w][di].push({id: "tristan-" + w + "-" + di, s: 1290, d: 30, k: "a", l: "Appel avec Tristan", det: "", ins: false, fixed: true});
          if (!seen.dodo) state.weeks[w][di].push({id: "dodo-" + w + "-" + di, s: 1350, d: 460, k: "d", l: "Dodo", det: "", ins: false, fixed: true});
          changed = true;
        }
        if (!state.dfl2) {
          state.weeks[w][di].push({id: "reveil-" + w + "-" + di, s: 370, d: 5, k: "o", l: "Réveil", det: "", ins: false});
          state.weeks[w][di].push({id: "matin-" + w + "-" + di, s: 375, d: 65, k: "o", l: "Routine du matin", det: "", ins: false});
          changed = true;
        }
      }
    });
    if (!state.dfl || !state.dfl2 || changed) { state.dfl = 1; state.dfl2 = 1; save(true); }
  }
  function pruneWeek() {   // les créneaux ajoutés « pour cette semaine » disparaissent le lundi suivant
    const wk = weekKey();
    Object.keys(state.weeks).forEach(w => state.weeks[w].forEach(day => {
      for (let i = day.length - 1; i >= 0; i--) {
        if (!day[i].ins) continue;
        if (!day[i].wk) day[i].wk = wk; else if (day[i].wk !== wk) day.splice(i, 1);
      }
    }));
  }
  // un jour « normal » (semaine paire/impaire/vacances…) : ses créneaux sont ceux du modèle, qu'on garde intact
  function estModele(di) {
    const k = weekKey() + "|" + di;
    return !(state.videOn && state.videOn[k] && state.jourVides && state.jourVides[k]) && !(state.manques && state.manques[k]);
  }
  // changements « seulement cette semaine » : rangés à part, le modèle ne bouge pas et revient le lundi suivant
  const cleModif = (di, id) => weekKey() + "|" + di + "|" + id;
  function modifDe(di, id) { return estModele(di) ? (state.modifs || {})[cleModif(di, id)] || null : null; }
  function effectif(it, di) {
    const m = modifDe(di, it.id);
    return m ? (m.cache ? null : {...it, ...m, modifie: true}) : it;
  }
  function manqueItems(di) {
    const base = seedWeek([MANQUE])[0];
    base.forEach((it, i) => { it.id = "manque-" + di + "-" + i; });
    return base;
  }
  function listeDe(di) {
    const k = weekKey() + "|" + di;
    if (state.videOn && state.videOn[k] && state.jourVides[k]) return state.jourVides[k];
    if (state.manques && state.manques[k]) {
      state.manqueAjouts = state.manqueAjouts || {};
      state.manqueAjouts[k] = state.manqueAjouts[k] || [];
      return state.manqueAjouts[k];
    }
    return state.weeks[typeDuJour(di)][di];
  }
  function jourComplet(di) {
    const k = weekKey() + "|" + di;
    if (state.videOn && state.videOn[k] && state.jourVides[k]) return state.jourVides[k];
    if (state.manques && state.manques[k]) return manqueItems(di).concat((state.manqueAjouts || {})[k] || []);
    return state.weeks[typeDuJour(di)][di];
  }
  function nettoyerSemaine() {
    const wk = weekKey() + "|";
    for (const champ of ["manques", "manqueAjouts", "jourVides", "videOn", "modifs"]) {
      state[champ] = state[champ] || {};
      Object.keys(state[champ]).forEach(k => { if (k.indexOf(wk) !== 0) delete state[champ][k]; });
    }
  }
  function decaler(liste, depuis, delta, sauf) {   // un ajout repousse ce qui suit (sauf les créneaux fixes)
    if (!delta) return;
    liste.forEach(x => { if (x !== sauf && !x.fixed && x.s >= depuis) x.s += delta; });
  }

  // ----- affichage (dans le style de Hope)
  let jourChoisi = null;
  const racine = () => $("#vue-edt");
  const ouverte = () => racine() && !racine().hidden;
  function heureTexte(it) {
    return it.k === "o" ? fmt(it.ds) : it.k === "d" ? fmt(it.ds) + " – " + fmt(it.de % 1440) : fmt(it.ds) + " – " + fmt(it.de);
  }
  function rendre() {
    const r = racine(); if (!r) return;
    ensureDefaults(); pruneWeek(); nettoyerSemaine();
    const days = state.weeks[state.week] || state.weeks.paire;
    const auj = (new Date().getDay() + 6) % 7;
    if (jourChoisi === null) jourChoisi = auj;
    const di = jourChoisi, kd = weekKey() + "|" + di;
    const manque = !!state.manques[kd], vide = !!(state.videOn && state.videOn[kd]);
    const dayList = jourComplet(di), vac = !manque && !vide ? vacancesDe(di) : null;
    const items = layout(dayList.map(it => effectif(it, di)).filter(Boolean))
      .map(it => ({...it, modifie: !!modifDe(di, it.id)}));
    const enleves = layout(dayList.filter(it => (modifDe(di, it.id) || {}).cache));   // « enlevés juste cette semaine »
    let tout = []; for (let i = 0; i < 7; i++) tout = tout.concat(jourComplet(i));
    const lundi = new Date(); lundi.setDate(lundi.getDate() - auj);
    const dateDe = i => { const d = new Date(lundi); d.setDate(lundi.getDate() + i); return d; };
    const menuOuvert = !!(r.querySelector("#e-menu") && !r.querySelector("#e-menu").hidden);

    r.innerHTML = `
      <div class="e-tete etroit">
        <div class="e-titre"><h2>Emploi du temps</h2><span id="e-statut" class="e-statut ${statutCl}">${esc(statutTxt)}</span></div>
        <div class="e-menu-wrap">
          <button class="rond-nav" id="e-points" aria-label="Menu">⋯</button>
          <div class="e-menu" id="e-menu" ${menuOuvert ? "" : "hidden"}>
            <button class="btn petit" data-e="tout-semaine">${allDone(tout) ? "↺ Tout décocher (semaine)" : "✅ Tout cocher (semaine)"}</button>
            <button class="btn petit" data-e="vacances">🏖️ Mes vacances</button>
            <button class="btn petit" data-e="historique">🕘 Versions précédentes</button>
            <button class="btn petit" data-e="reset">🔄 Remettre l'emploi du temps de départ</button>
            ${session ? `<button class="btn petit" data-e="deco">👋 Se déconnecter du compte</button>`
                      : `<button class="btn petit jaune" data-e="connexion">☁️ Se connecter au compte</button>`}
          </div>
        </div>
      </div>
      ${bandeauSauvegarde()}
      <div class="e-semaines etroit" role="radiogroup" aria-label="Type de semaine">
        ${WEEKS.map(w => `<button class="chip ${state.week === w[0] ? "on" : ""}" data-week="${w[0]}" role="radio" aria-checked="${state.week === w[0]}">${esc(w[1])}</button>`).join("")}
      </div>
      <div class="bandeau-jours">
        ${NAMES.map((n, i) => `<button class="jour-btn ${i === di ? "sel" : ""} ${i === auj ? "auj" : ""}" data-ejour="${i}">
          <span class="nom">${n.slice(0, 3).toLowerCase()}</span><span class="num">${dateDe(i).getDate()}</span>
          <span class="pt">${state.manques[weekKey() + "|" + i] ? "😷" : (state.videOn || {})[weekKey() + "|" + i] ? "🫥" : vacancesDe(i) ? "🏖️" : ""}</span></button>`).join("")}
      </div>
      <div class="jour-unique e-jour ${di === auj ? "ajd" : ""}">
        <div class="e-jour-tete">
          <h2>${NAMES[di]} <small>${dateDe(di).getDate()} ${dateDe(di).toLocaleDateString("fr-FR", {month: "long"})}</small></h2>
          ${manque ? `<span class="pastille">😷 cours manqué</span>` : vide ? `<span class="pastille">🫥 jour vide</span>`
            : vac ? `<span class="pastille e-vac">🏖️ ${esc(vac.nom)}</span>` : ""}
        </div>
        <div class="e-actions">
          <button class="chip ${manque ? "on" : ""}" data-manque="${di}">😷 Cours manqué${manque ? " ✓" : ""}</button>
          <button class="chip ${vide ? "on" : ""}" data-vide="${di}">🫥 Jour vide${vide ? " ✓" : ""}</button>
          <button class="chip" data-chkday="${di}">${allDone(dayList) ? "↺ Tout décocher" : "✅ Tout cocher"}</button>
        </div>
        <div class="e-liste" id="e-liste">
          ${items.map(it => {
            const done = isDone(it.id), bloque = manque && String(it.id).indexOf("manque-") === 0;
            return `<div class="e-wrap">
              <button class="e-case k-${it.k} ${it.ins ? "ins" : ""} ${done ? "fait" : ""}" style="--e:${COULEUR[it.k] || "#fff"}"
                data-id="${esc(it.id)}" data-day="${di}" ${it.fixed ? 'data-fixed="1"' : ""} ${bloque ? "disabled" : ""}>
                <span class="e-h">${esc(heureTexte(it))}${it.fixed ? " · 📌" : ""}${it.ins ? " · cette semaine" : ""}${it.modifie ? " · ✏️ changé cette semaine" : ""}</span>
                <span class="e-l">${esc(it.l)}</span>
                ${it.det ? `<span class="e-d">${esc(it.det)}</span>` : ""}
              </button>
              <button class="rond e-ck ${done ? "on" : ""}" data-check="${esc(it.id)}" aria-label="Fait" aria-pressed="${done}">${done ? "✓" : ""}</button>
            </div>`;
          }).join("") || `<div class="vide">Rien de prévu 🌿</div>`}
        </div>
        <button class="btn jaune e-ajout" data-add="${di}">➕ Ajouter un créneau</button>
        ${enleves.length ? `<div class="e-enleves">
          <div class="e-enleves-titre">🙈 Enlevés juste cette semaine <span>(ils reviennent lundi)</span></div>
          ${enleves.map(it => `<div class="e-enleve">
            <span class="e-enleve-nom"><b>${esc(it.l)}</b> · ${esc(heureTexte(it))}</span>
            <span class="e-enleve-btns">
              <button class="btn petit" data-remettre-e="${esc(it.id)}">↩️ Remettre</button>
              <button class="btn petit e-suppr" data-toujours-e="${esc(it.id)}">🗑️ Pour toujours</button>
            </span></div>`).join("")}
        </div>` : ""}
      </div>
      <p class="sous etroit e-aide">Touche un créneau pour le modifier. Appuie longtemps dessus puis glisse pour le changer de place. Le rond à droite se coche quand c'est fait : tout se remet à zéro chaque lundi.</p>`;
  }

  // ----- feuille « créneau » (ajouter / modifier)
  let modal = null, selDays = [];
  function feuille() {
    let f = $("#e-feuille");
    if (!f) {
      f = document.createElement("div"); f.id = "e-feuille";
      f.innerHTML = `<div class="feuille" role="dialog" aria-modal="true" aria-labelledby="e-mtitre"></div>`;
      document.body.appendChild(f);
      f.addEventListener("click", clicFeuille);
      f.addEventListener("input", saisieFeuille);
      f.addEventListener("keydown", e => {
        if (e.key === "Escape") fermer();
        if (e.key === "Enter" && e.target.tagName === "INPUT" && modal && (modal.mode === "add" || modal.mode === "edit")) enregistrer();
      });
    }
    return f;
  }
  function dessinerFeuille(it) {
    const edit = modal.mode === "edit";
    $("#e-feuille .feuille").onclick = $("#e-feuille .feuille").oninput = null;
    $("#e-feuille .feuille").innerHTML = `
      <h3 id="e-mtitre">${edit ? "✏️ Modifier le créneau" : "➕ Nouveau créneau"}</h3>
      <label class="champ">Nom<input id="e-nom" type="text" maxlength="60" placeholder="Ex. Déjeuner avec amis" value="${esc(it ? it.l : "")}"></label>
      <div class="champ">Couleur</div>
      <div class="choix" id="e-couleurs">${PALETTE.map(c => `<button type="button" class="chip e-coul ${modal.kind === c[0] ? "on" : ""}" data-kind="${c[0]}" style="--e:${c[2]}">${c[1]}</button>`).join("")}</div>
      <div class="e-heures">
        <label class="champ">Début<input id="e-debut" type="time" step="60" value="${it ? hm(it.s) : "13:00"}"></label>
        <label class="champ">Fin<input id="e-fin" type="time" step="60" value="${it ? hm(it.s + it.d) : "14:00"}"></label>
        <label class="champ">Durée (min)<input id="e-duree" type="number" min="0" max="720" step="1" value="${it ? it.d : 60}"></label>
      </div>
      <label class="champ">Note<textarea id="e-note" maxlength="200" placeholder="Ex. Ils ont proposé le restau à 12h30">${esc(it ? it.det || "" : "")}</textarea></label>
      <div id="e-jours-zone" ${modal.habituel && modal.dejaModifie ? "hidden" : ""}>
        <div class="champ">Jour(s)</div>
        <div class="choix" id="e-jours"></div>
      </div>
      <label class="e-chk"><input type="checkbox" id="e-def" ${it && !it.ins ? "checked" : ""}> 📌 Par défaut (ne disparaît pas le lundi suivant)</label>
      ${modal.habituel ? `<label class="e-chk" id="e-garder-h-ligne"><input type="checkbox" id="e-garder-h" ${modal.dejaModifie ? "" : "checked"}> 🕐 Horaires par défaut (les heures restent les semaines suivantes)</label>
      <p class="sous e-aide-h" id="e-aide-h" style="margin:2px 2px 0 36px;font-size:14px">${modal.dejaModifie
        ? "Décoché : ces heures valent juste cette semaine. Lundi, le créneau reprend son heure habituelle."
        : "Décoche si la nouvelle heure vaut juste cette semaine : lundi, le créneau reprendra son heure habituelle."}</p>` : ""}
      <p id="e-err" class="e-err" hidden></p>
      <div class="boutons">
        <button class="btn jaune" data-f="save">Enregistrer ✨</button>
        <button class="btn" data-f="cancel">Annuler</button>
        ${edit && modal.dejaModifie ? `<button class="btn" data-f="habitude">↩️ Remettre comme d'habitude</button>` : ""}
        ${edit && modal.habituel ? `<button class="btn" data-f="cacher">🙈 Enlever juste cette semaine</button>` : ""}
        ${edit ? `<button class="btn e-suppr" data-f="delete">🗑️ Supprimer${modal.habituel ? " pour toujours" : ""}</button>` : ""}
      </div>`;
    dessinerJours();
  }
  function dessinerJours() {
    const all = selDays.length === 7, edit = modal && modal.mode === "edit";
    $("#e-jours").innerHTML = (edit ? "" : `<button type="button" class="chip ${all ? "on" : ""}" data-all="1">Tous les jours</button>`) +
      NAMES.map((n, i) => `<button type="button" class="chip ${selDays.indexOf(i) >= 0 ? "on" : ""}" data-d="${i}">${n.slice(0, 3)}</button>`).join("");
  }
  function ouvrirAjout(day) {
    modal = {mode: "add", day, kind: "c"}; selDays = [day];
    feuille().classList.add("ouvert"); dessinerFeuille(null); $("#e-nom").focus();
  }
  function ouvrirEdition(id, day) {
    const base = listeDe(day).find(x => x.id === id); if (!base) return;
    const it = effectif(base, day) || base;
    const habituel = estModele(day) && !base.ins;   // créneau par défaut : on peut le changer juste cette semaine
    const dejaModifie = !!modifDe(day, id);
    // cases décochées au départ : un changement ne touche pas tes horaires ni ton nom habituels sans que tu le choisisses
    modal = {mode: "edit", id, day, kind: it.k, habituel, dejaModifie}; selDays = [day];
    feuille().classList.add("ouvert"); dessinerFeuille(it);
  }
  function fermer() { const f = $("#e-feuille"); if (f) f.classList.remove("ouvert"); modal = null; }
  function dureeSaisie() {
    const v = $("#e-duree").value.trim(); if (v === "") return 60;
    const n = Math.round(Number(v)); if (isNaN(n)) return 60;
    return Math.max(0, Math.min(720, n));
  }
  function saisieFeuille(e) {   // début, fin et durée restent liés
    if (e.target.id === "e-garder-h") { const z = $("#e-jours-zone"); if (z) z.hidden = !e.target.checked; return; }
    if (e.target.id === "e-def" && $("#e-garder-h-ligne")) {
      $("#e-garder-h-ligne").hidden = $("#e-aide-h").hidden = !e.target.checked;
      if (!e.target.checked) $("#e-jours-zone").hidden = false;
      else $("#e-jours-zone").hidden = !$("#e-garder-h").checked;
      return;
    }
    const deb = $("#e-debut"), fin = $("#e-fin"), dur = $("#e-duree");
    if (e.target === deb || e.target === dur) { if (deb.value) fin.value = hm(hmToMin(deb.value) + dureeSaisie()); }
    if (e.target === fin && fin.value && deb.value) { const d = hmToMin(fin.value) - hmToMin(deb.value); if (d >= 0) dur.value = d; }
  }
  function clicFeuille(e) {
    if (e.target.id === "e-feuille") return fermer();
    const k = e.target.closest("[data-kind]");
    if (k) { modal.kind = k.dataset.kind; document.querySelectorAll("#e-couleurs .chip").forEach(b => b.classList.toggle("on", b === k)); return; }
    const j = e.target.closest("[data-d],[data-all]");
    if (j) {
      const edit = modal.mode === "edit";
      if (j.hasAttribute("data-all")) selDays = selDays.length === 7 ? [] : [0, 1, 2, 3, 4, 5, 6];
      else { const i = +j.dataset.d; selDays = edit ? [i] : selDays.indexOf(i) >= 0 ? selDays.filter(x => x !== i) : selDays.concat([i]); }
      return dessinerJours();
    }
    const f = e.target.closest("[data-f]"); if (!f) return;
    if (f.dataset.f === "cancel") return fermer();
    if (f.dataset.f === "habitude") {
      if (state.modifs) delete state.modifs[cleModif(modal.day, modal.id)];
      save(); fermer(); return rendre();
    }
    if (f.dataset.f === "save") return enregistrer();
    if (f.dataset.f === "cacher") {   // il revient lundi prochain
      state.modifs = state.modifs || {}; state.modifs[cleModif(modal.day, modal.id)] = {cache: true};
      save(); fermer(); return rendre();
    }
    if (f.dataset.f === "delete") {
      if (f.dataset.sur !== "1") { f.dataset.sur = "1"; f.textContent = "🗑️ Sûre ? Re-clique"; return; }
      if (state.modifs) delete state.modifs[cleModif(modal.day, modal.id)];
      const list = listeDe(modal.day), idx = list.findIndex(x => x.id === modal.id);
      if (idx >= 0) list.splice(idx, 1);
      save(); fermer(); rendre();
    }
  }
  function enregistrer() {
    const err = $("#e-err"); err.hidden = true;
    const deb = $("#e-debut").value;
    if (!deb) { err.textContent = "Indique une heure de début 🙂"; err.hidden = false; return; }
    if (modal.mode === "add" && !selDays.length) { err.textContent = "Choisis au moins un jour 🙂"; err.hidden = false; return; }
    const name = $("#e-nom").value.trim() || "Créneau", s = hmToMin(deb), d = dureeSaisie();
    const note = $("#e-note").value.trim(), def = $("#e-def") ? $("#e-def").checked : true;
    if (modal.mode === "edit" && modal.habituel && def && !$("#e-garder-h").checked) {
      // créneau par défaut, mais horaires seulement cette semaine : le nom/couleur/note changent pour de bon,
      // l'heure est rangée à part et lundi le créneau reprend son heure habituelle
      const base = listeDe(modal.day).find(x => x.id === modal.id);
      if (!base) { fermer(); return; }
      Object.assign(base, {k: modal.kind, l: name, det: note});
      state.modifs = state.modifs || {};
      if (s !== base.s || d !== base.d) state.modifs[cleModif(modal.day, modal.id)] = {s, d};
      else delete state.modifs[cleModif(modal.day, modal.id)];
      save(); fermer(); return rendre();
    }
    if (modal.mode === "edit" && state.modifs) delete state.modifs[cleModif(modal.day, modal.id)];
    if (modal.mode === "add") {
      selDays.forEach(dd => {
        const nouveau = {id: newId(), s, d, k: modal.kind, l: name, det: note, ins: !def, wk: def ? undefined : weekKey()};
        const liste = listeDe(dd); decaler(liste, s, d, null); liste.push(nouveau);
      });
    } else {
      const list = listeDe(modal.day), idx = list.findIndex(x => x.id === modal.id);
      if (idx >= 0) {
        const it = list.splice(idx, 1)[0], finAvant = it.s + it.d;
        Object.assign(it, {s, d, k: modal.kind, l: name, det: note, ins: !def});
        if (it.ins) it.wk = it.wk || weekKey(); else delete it.wk;
        const cible = listeDe(selDays.length ? selDays[0] : modal.day);
        decaler(cible, finAvant, (s + d) - finAvant, null); cible.push(it);
      }
    }
    save(); fermer(); rendre();
  }

  // ----- tes vacances (Hope passe tout seul en « Jour de vacances » ces jours-là)
  function ouvrirVacances() {
    modal = {mode: "vacances", liste: (Array.isArray(state.vacances) ? state.vacances : VACANCES_DEFAUT).map(v => ({...v}))};
    feuille().classList.add("ouvert");
    dessinerVacances();
  }
  function dessinerVacances() {
    const f = $("#e-feuille .feuille");
    f.innerHTML = `
      <h3>🏖️ Mes vacances</h3>
      <p class="sous" style="margin:0">Ces jours-là, Hope prend ton modèle « Jour de vacances » au lieu de la semaine paire ou impaire (ici, dans « Ma semaine » et pour tes notifs).</p>
      ${modal.liste.map((v, i) => `<div class="e-vac-ligne">
        <label class="champ">Nom<input data-v="${i}" data-c="nom" type="text" maxlength="40" value="${esc(v.nom)}"></label>
        <div class="e-dates">
          <label class="champ">1er jour sans cours<input data-v="${i}" data-c="debut" type="date" value="${esc(v.debut)}"></label>
          <label class="champ">Jour de la rentrée<input data-v="${i}" data-c="fin" type="date" value="${esc(v.fin)}"></label>
        </div>
        <button class="btn petit" data-vsuppr="${i}">🗑️ Enlever</button>
      </div>`).join("")}
      <button class="btn petit" data-vajout style="margin-top:12px">➕ Ajouter des vacances</button>
      <p id="e-err" class="e-err" hidden></p>
      <div class="boutons"><button class="btn jaune" data-vsave>Enregistrer ✨</button><button class="btn" data-f="cancel">Annuler</button></div>`;
    f.oninput = e => { const t = e.target; if (t.dataset.v !== undefined) modal.liste[+t.dataset.v][t.dataset.c] = t.value; };
    f.onclick = e => {
      if (e.target.closest("[data-vajout]")) { modal.liste.push({nom: "Vacances", debut: "", fin: ""}); return dessinerVacances(); }
      const sp = e.target.closest("[data-vsuppr]");
      if (sp) { modal.liste.splice(+sp.dataset.vsuppr, 1); return dessinerVacances(); }
      if (e.target.closest("[data-vsave]")) {
        const liste = modal.liste.filter(v => v.debut || v.fin);
        const mauvaise = liste.find(v => !v.debut || !v.fin || v.fin <= v.debut);
        if (mauvaise) { const err = $("#e-err"); err.hidden = false; err.textContent = `« ${mauvaise.nom} » : il faut un 1er jour, et une rentrée après ce jour 🙂`; return; }
        state.vacances = liste.sort((a, b) => a.debut.localeCompare(b.debut));
        f.onclick = f.oninput = null; save(); fermer(); rendre();
      }
    };
  }

  // ----- deux versions différentes : aperçu de la journée dans chacune, et c'est toi qui choisis
  function apercu(txt) {
    const sauv = state;
    try {
      const st = JSON.parse(txt); if (!st || !st.weeks || !st.weeks.paire) return [];
      for (const c of ["manques", "manqueAjouts", "jourVides", "videOn", "modifs"]) st[c] = st[c] || {};
      state = st;
      const di = (new Date().getDay() + 6) % 7;
      return layout(jourComplet(di).map(it => effectif(it, di)).filter(Boolean)).filter(x => x.k !== "d").map(x => fmt(x.ds) + " " + x.l);
    } catch (e) { return []; } finally { state = sauv; }
  }
  const quandTxt = t => t ? new Date(t).toLocaleString("fr-FR", {weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit"}) : "date inconnue";
  function choisirVersion(ici, tIci, ligne, tLigne) {
    modal = {mode: "versions"};
    feuille().classList.add("ouvert");
    const f = $("#e-feuille .feuille");
    const bloc = (cle, titre, t, txt) => `<button class="e-version" data-version="${cle}">
      <b>${titre}</b><span>changée ${esc(quandTxt(t))}</span>
      <span class="e-version-jour">Aujourd'hui : ${esc(apercu(txt).slice(0, 6).join(" · ") || "rien")}</span></button>`;
    f.innerHTML = `
      <h3>🤔 Deux versions différentes</h3>
      <p class="sous" style="margin:0">Cet appareil et ton compte n'ont pas le même emploi du temps. Laquelle garder ?
        L'autre est mise de côté : tu pourras la reprendre si tu te trompes.</p>
      ${bloc("appareil", "📱 Celle de cet appareil", tIci, ici)}
      ${bloc("compte", "☁️ Celle de ton compte", tLigne, ligne)}`;
    f.onclick = async e => {
      const b = e.target.closest("[data-version]"); if (!b) return;
      f.onclick = null;
      if (b.dataset.version === "appareil") {
        mettreDeCote("compte", ligne, tLigne);
        state = JSON.parse(ici); save();
      } else {
        mettreDeCote("appareil", ici, tIci);
        localStorage.removeItem(ATTENTE); localStorage.removeItem(ATTENTE_T);
        garderVersion(localStorage.getItem(KEY), "remplacée par celle du compte");
        state = JSON.parse(ligne); localStorage.setItem(KEY, ligne);
        window.dispatchEvent(new Event("hope-edt"));
      }
      fermer(); statut("☁️ Synchronisé", "ok"); rendre();
    };
  }
  function ouvrirHistorique() {
    let h = [];
    try { h = JSON.parse(localStorage.getItem(HISTORIQUE) || "[]"); } catch (e) {}
    modal = {mode: "historique"};
    feuille().classList.add("ouvert");
    const f = $("#e-feuille .feuille");
    f.innerHTML = `
      <h3>🕘 Versions précédentes</h3>
      <p class="sous" style="margin:0">Les dernières versions de ton emploi du temps gardées sur cet appareil. Si tu en reprends une,
        celle d'aujourd'hui est gardée ici aussi : tu peux toujours revenir.</p>
      ${h.length ? h.map((v, i) => `<button class="e-version" data-hist="${i}">
          <b>${esc(quandTxt(v.t))}</b><span>${esc(v.pourquoi || "")}</span>
          <span class="e-version-jour">Aujourd'hui dans cette version : ${esc(apercu(v.valeur).slice(0, 6).join(" · ") || "rien")}</span></button>`).join("")
        : `<div class="vide" style="margin-top:14px">Pas encore de version gardée sur cet appareil.</div>`}
      <div class="boutons"><button class="btn" data-f="cancel">Fermer</button></div>`;
    f.onclick = e => {
      const b = e.target.closest("[data-hist]"); if (!b) return;
      if (b.dataset.sur !== "1") { b.dataset.sur = "1"; b.querySelector("b").textContent += " · touche encore pour la reprendre"; return; }
      const v = h[+b.dataset.hist]; f.onclick = null;
      state = JSON.parse(v.valeur); save();      // save() garde d'abord la version actuelle dans l'historique
      fermer(); rendre();
    };
  }
  function bandeauSauvegarde() {
    let sv = null;
    try { sv = JSON.parse(localStorage.getItem(SAUVEGARDE)); } catch (e) {}
    if (!sv || !sv.valeur || Date.now() - sv.quand > 7 * 864e5) return "";
    return `<div class="e-sauvegarde etroit">⚠️ Deux versions de ton emploi du temps se sont croisées. Hope a gardé la plus récente
      et a mis de côté ${sv.quoi === "compte" ? "celle de ton compte" : "celle de cet appareil"} (changée ${esc(quandTxt(sv.t))}).
      <div class="e-sauvegarde-btns"><button class="btn petit" data-e="reprendre">↩️ Reprendre l'autre version</button>
      <button class="btn petit" data-e="garder">✖️ C'est bon</button></div></div>`;
  }

  // ----- connexion au compte (la même que dans ton appli emploi du temps)
  function ouvrirConnexion() {
    modal = {mode: "connexion"};
    feuille().classList.add("ouvert");
    $("#e-feuille .feuille").innerHTML = `
      <h3>☁️ Se connecter</h3>
      <p class="sous" style="margin:0">Le même compte que ton appli emploi du temps : tu retrouves tes créneaux sur tous tes appareils (et dans Differents).</p>
      <label class="champ">Adresse mail<input id="e-mail" type="email" autocomplete="username"></label>
      <label class="champ">Mot de passe<input id="e-mdp" type="password" autocomplete="current-password"></label>
      <p id="e-err" class="e-err" hidden></p>
      <div class="boutons"><button class="btn jaune" data-c="go">Se connecter</button><button class="btn" data-f="cancel">Annuler</button></div>`;
    $("#e-feuille .feuille").onclick = async e => {
      if (!e.target.closest('[data-c="go"]')) return;
      const err = $("#e-err"); err.hidden = false; err.textContent = "Connexion…";
      if (!client) { err.textContent = "Le service de connexion n'a pas chargé (hors ligne ?)."; return; }
      const {data, error} = await client.auth.signInWithPassword({email: $("#e-mail").value.trim(), password: $("#e-mdp").value});
      if (error) { err.textContent = "Connexion impossible : vérifie l'adresse et le mot de passe."; return; }
      session = data.session; $("#e-feuille .feuille").onclick = null; fermer();
      statut("Synchronisation…"); await tirer(true); rendre();
    };
  }

  // ----- clics dans la vue
  document.addEventListener("click", e => {
    if (!ouverte()) return;
    const r = racine(); if (!r.contains(e.target)) { const m = $("#e-menu"); if (m) m.hidden = true; return; }
    if (suppressClick) { suppressClick = false; return; }
    if (e.target.closest("#e-points")) { $("#e-menu").hidden = !$("#e-menu").hidden; return; }
    if (!e.target.closest("#e-menu") && $("#e-menu")) $("#e-menu").hidden = true;
    const a = e.target.closest("[data-e]");
    if (a) {
      const quoi = a.dataset.e;
      if (quoi === "tout-semaine") { let all = []; for (let i = 0; i < 7; i++) all = all.concat(jourComplet(i)); return checkItems(all, !allDone(all)); }
      if (quoi === "reset") {
        if (a.dataset.sur !== "1") { a.dataset.sur = "1"; a.textContent = "⚠️ Sûre ? Tes modifs seront perdues. Re-clique"; return; }
        state = seed(); save(); return rendre();
      }
      if (quoi === "deco") { client.auth.signOut().then(() => { session = null; statut("Déconnectée : tes changements restent sur cet appareil", "ko"); rendre(); }); return; }
      if (quoi === "connexion") return ouvrirConnexion();
      if (quoi === "vacances") return ouvrirVacances();
      if (quoi === "historique") return ouvrirHistorique();
      if (quoi === "garder") { localStorage.removeItem(SAUVEGARDE); return rendre(); }
      if (quoi === "reprendre") {   // on échange : la version mise de côté revient, l'actuelle est mise de côté à son tour
        let sv = null; try { sv = JSON.parse(localStorage.getItem(SAUVEGARDE)); } catch (e2) {}
        if (!sv) return rendre();
        const actuelle = JSON.stringify(state);
        state = JSON.parse(sv.valeur); save();
        mettreDeCote(sv.quoi === "compte" ? "appareil" : "compte", actuelle, Date.now());
        return rendre();
      }
    }
    const w = e.target.closest("[data-week]");
    if (w) { state.week = w.dataset.week; save(); return rendre(); }
    const j = e.target.closest("[data-ejour]");
    if (j) { jourChoisi = +j.dataset.ejour; return rendre(); }
    const vd = e.target.closest("[data-vide]");
    if (vd) {
      const k = weekKey() + "|" + +vd.dataset.vide;
      state.jourVides = state.jourVides || {}; state.manques = state.manques || {}; state.videOn = state.videOn || {};
      if (state.videOn[k]) delete state.videOn[k];        // ce qui a été saisi reste jusqu'au lundi suivant
      else { state.videOn[k] = true; if (!state.jourVides[k]) state.jourVides[k] = []; delete state.manques[k]; }
      save(); return rendre();
    }
    const mq = e.target.closest("[data-manque]");
    if (mq) {
      const k = weekKey() + "|" + +mq.dataset.manque;
      state.manques = state.manques || {};
      if (state.manques[k]) delete state.manques[k]; else { state.manques[k] = true; if (state.videOn) delete state.videOn[k]; }
      save(); return rendre();
    }
    const cd = e.target.closest("[data-chkday]");
    if (cd) { const its = jourComplet(+cd.dataset.chkday); return checkItems(its, !allDone(its)); }
    const ck = e.target.closest("[data-check]");
    if (ck) return toggleDone(ck.dataset.check);
    const ad = e.target.closest("[data-add]");
    if (ad) return ouvrirAjout(+ad.dataset.add);
    const re = e.target.closest("[data-remettre-e]");
    if (re) { if (state.modifs) delete state.modifs[cleModif(jourChoisi, re.dataset.remettreE)]; save(); return rendre(); }
    const pt = e.target.closest("[data-toujours-e]");
    if (pt) {
      if (pt.dataset.sur !== "1") { pt.dataset.sur = "1"; pt.textContent = "🗑️ Sûre ? Re-clique"; return; }
      const id = pt.dataset.toujoursE;
      if (state.modifs) delete state.modifs[cleModif(jourChoisi, id)];
      const list = listeDe(jourChoisi), idx = list.findIndex(x => x.id === id);
      if (idx >= 0) list.splice(idx, 1);
      save(); return rendre();
    }
    const it = e.target.closest("[data-id]");
    if (it && !it.disabled) ouvrirEdition(it.dataset.id, +it.dataset.day);
  });

  // ----- appui long puis glisser pour changer un créneau de place (comme dans ton appli)
  let pressTimer = null, pressStart = null, drag = null, suppressClick = false, scrollRaf = null;
  const DELAI = 300, TOLERANCE = 10, BORD = 70;
  document.addEventListener("pointerdown", e => {
    if (!ouverte() || (e.button !== undefined && e.button !== 0)) return;
    const btn = e.target.closest("#e-liste [data-id]");
    if (!btn || btn.disabled || btn.getAttribute("data-fixed") || e.target.closest("[data-check]")) return;
    pressStart = {x: e.clientX, y: e.clientY, id: btn.dataset.id, di: +btn.dataset.day, el: btn.parentNode};
    pressStart.el.classList.add("presse");
    clearTimeout(pressTimer); pressTimer = setTimeout(startDrag, DELAI);
  });
  document.addEventListener("contextmenu", e => { if (pressStart || drag) e.preventDefault(); });
  function annulerAppui() { clearTimeout(pressTimer); if (pressStart) pressStart.el.classList.remove("presse"); pressStart = null; }
  function startDrag() {
    if (!pressStart) return;
    const ps = pressStart; pressStart = null; ps.el.classList.remove("presse");
    const freres = Array.from(ps.el.parentNode.children).filter(n => n.classList.contains("e-wrap"));
    const ids = listeDe(ps.di).map(x => x.id), sy = window.scrollY;
    const infos = freres.map(n => {
      const r = n.getBoundingClientRect(), b = n.querySelector("[data-id]");
      return {el: n, id: b ? b.dataset.id : null, top: r.top + sy, h: r.height, valide: !!(b && ids.indexOf(b.dataset.id) >= 0)};
    });
    const from = freres.indexOf(ps.el), me = infos[from];
    const pas = from < infos.length - 1 ? infos[from + 1].top - me.top : me.h + 10;
    drag = {id: ps.id, di: ps.di, el: ps.el, y0: ps.y, sy0: sy, lastY: ps.y, infos, from, pas, target: null, pos: null};
    infos.forEach((it, i) => { if (i !== from) it.el.classList.add("glisse-autre"); });
    ps.el.classList.add("lift");
    if (navigator.vibrate) navigator.vibrate(15);
    boucleScroll();
  }
  function suivre() {
    const d = drag, dy = (d.lastY - d.y0) + (window.scrollY - d.sy0);
    d.el.style.transform = "translateY(" + dy + "px) scale(1.03)";
    const me = d.infos[d.from], centre = me.top + me.h / 2 + dy;
    let dernierBas = -1, premierHaut = -1;
    d.infos.forEach((it, i) => {
      if (i === d.from) return;
      const mid = it.top + it.h / 2; let t = 0;
      if (i > d.from && centre > mid) { t = -d.pas; dernierBas = i; }
      if (i < d.from && centre < mid) { t = d.pas; if (premierHaut < 0) premierHaut = i; }
      it.el.style.transform = t ? "translateY(" + t + "px)" : "";
    });
    d.target = null; d.pos = null;
    if (dernierBas >= 0) { for (let i = dernierBas; i > d.from; i--) if (d.infos[i].valide) { d.target = d.infos[i].id; d.pos = "after"; break; } }
    else if (premierHaut >= 0) { for (let j = premierHaut; j < d.from; j++) if (d.infos[j].valide) { d.target = d.infos[j].id; d.pos = "before"; break; } }
  }
  function boucleScroll() {
    if (!drag) { scrollRaf = null; return; }
    const y = drag.lastY; let v = 0;
    if (y < BORD) v = -Math.ceil((BORD - y) / 6); else if (y > window.innerHeight - BORD) v = Math.ceil((y - (window.innerHeight - BORD)) / 6);
    if (v) { window.scrollBy(0, v); suivre(); }
    scrollRaf = requestAnimationFrame(boucleScroll);
  }
  document.addEventListener("touchmove", e => { if (drag) e.preventDefault(); }, {passive: false});
  document.addEventListener("pointermove", e => {
    if (pressStart && !drag) {
      if (Math.abs(e.clientX - pressStart.x) > TOLERANCE || Math.abs(e.clientY - pressStart.y) > TOLERANCE) annulerAppui();
      return;
    }
    if (!drag) return;
    drag.lastY = e.clientY; suivre();
  });
  function moveItem(d) {   // les créneaux entre départ et arrivée s'enchaînent, chacun garde sa durée ; les fixes ne bougent pas
    const list = listeDe(d.di);
    const tri = list.slice().sort((x, y) => (x.s - y.s) || (Number(y.ins) - Number(x.ins)));
    const from = tri.findIndex(x => x.id === d.id), ti = tri.findIndex(x => x.id === d.target);
    if (from < 0 || ti < 0 || tri[from].fixed) return;
    const lo = Math.min(from, ti), hi = Math.max(from, ti), block = tri.slice(lo, hi + 1), dragged = tri[from];
    const rest = block.filter(x => x !== dragged), at = rest.indexOf(tri[ti]);
    rest.splice(d.pos === "before" ? at : at + 1, 0, dragged);
    let cur = Math.min.apply(null, block.filter(x => !x.fixed).map(x => x.s));
    rest.forEach(x => { if (x.fixed) return; x.s = cur; cur += x.d; });
    tri.splice(lo, block.length, ...rest);
    list.length = 0; tri.forEach(x => list.push(x));
    save();
  }
  function endDrag() {
    annulerAppui();
    if (!drag) return;
    const d = drag; drag = null;
    if (scrollRaf) cancelAnimationFrame(scrollRaf); scrollRaf = null;
    if (d.target) moveItem(d);
    suppressClick = true; setTimeout(() => { suppressClick = false; }, 400);
    rendre();
  }
  document.addEventListener("pointerup", endDrag);
  document.addEventListener("pointercancel", endDrag);

  // ----- ce que Hope appelle
  window.EmploiDuTemps = {
    ouvrir() { const st = load(); if (st) state = st; rendre(); if (session) tirer(); else demarrerCompte(); },
    rendre,
    demarrer: demarrerCompte,      // au déverrouillage : récupère ta dernière version en ligne
    couleurs: COULEUR
  };
})();
