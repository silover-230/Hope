"""Notifications sur le téléphone via ntfy (appli gratuite)."""
from __future__ import annotations

import json
import os

import requests

SERVEUR = os.environ.get("NTFY_SERVEUR", "https://ntfy.sh").rstrip("/")


def envoyer(sujet: str, titre: str, message: str, lien: str | None = None,
            tags: list[str] | None = None, bouton_ok: bool = False, priorite: int = 3) -> None:
    if not sujet:
        print(f"[notif ignorée, pas de sujet ntfy] {titre} : {message}")
        return
    corps = {"topic": sujet, "title": titre, "message": message, "priority": priorite,
             "tags": tags or []}
    if lien:
        corps["click"] = lien
    if bouton_ok:
        corps["actions"] = [{"action": "http", "label": "C'est parti ✅", "url": f"{SERVEUR}/{sujet}-ok",
                             "method": "POST", "body": "ok", "clear": True}]
    try:
        requests.post(SERVEUR, data=json.dumps(corps).encode("utf-8"), timeout=20).raise_for_status()
    except Exception as e:
        print(f"[notif] échec : {e}")


def a_commence_depuis(sujet: str, depuis_ts: int) -> bool:
    """Vrai si tu as appuyé sur « C'est parti » (notif ou site) depuis ce moment."""
    if not sujet:
        return False
    try:
        r = requests.get(f"{SERVEUR}/{sujet}-ok/json", params={"poll": "1", "since": str(depuis_ts)},
                         timeout=20)
        r.raise_for_status()
    except Exception as e:
        print(f"[notif] lecture des « c'est parti » impossible : {e}")
        return False
    for ligne in r.text.splitlines():
        try:
            if json.loads(ligne).get("event") == "message":
                return True
        except ValueError:
            continue
    return False
