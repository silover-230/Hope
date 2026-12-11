"""Chiffrement des données de Hope.

Le dépôt GitHub est public (c'est ce qui permet GitHub Pages gratuit),
donc tes devoirs sont chiffrés avec ton « code Hope » avant d'être publiés.
Le site les déchiffre dans ton navigateur (même méthode : PBKDF2 + AES-GCM).
"""
from __future__ import annotations

import base64
import json
import os

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ITERATIONS = 250_000


def _cle(code: str, sel: bytes) -> bytes:
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=sel, iterations=ITERATIONS)
    return kdf.derive(code.encode("utf-8"))


def chiffrer(donnees: dict, code: str) -> dict:
    sel, iv = os.urandom(16), os.urandom(12)
    clair = json.dumps(donnees, ensure_ascii=False).encode("utf-8")
    ct = AESGCM(_cle(code, sel)).encrypt(iv, clair, None)
    b = lambda x: base64.b64encode(x).decode("ascii")
    return {"v": 1, "iter": ITERATIONS, "sel": b(sel), "iv": b(iv), "ct": b(ct)}


def dechiffrer(boite: dict, code: str) -> dict:
    d = lambda x: base64.b64decode(x)
    cle = _cle(code, d(boite["sel"]))
    clair = AESGCM(cle).decrypt(d(boite["iv"]), d(boite["ct"]), None)
    return json.loads(clair.decode("utf-8"))
