"""Who is asking? A key for each person, or a token signed by the login of the company (OpenID Connect).

The access file:
  people:                      # keys made with `python -m behest_gate key`; only their hash stands here
    maria: {key_sha256: ..., role: manager}
  identity:                    # and/or the company's login
    issuer: https://login.example.com
    audience: behest
    keys: https://login.example.com/jwks.json      # or a file
    name_claim: email          # default: sub
    role_claim: role           # default: role
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import threading
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

LEEWAY, KEEP_KEYS, MOST = 60, 3600.0, 1_000_000


class NotKnown(Exception):
    """This person is not known, or the token does not hold."""


@dataclass(frozen=True)
class Person:
    name: str
    role: str | None = None


def new_key() -> tuple[str, str]:
    key = "bh_" + secrets.token_urlsafe(32)
    return key, hashlib.sha256(key.encode()).hexdigest()


def _part(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _number(text: str) -> int:
    return int.from_bytes(_part(text), "big")


class Login:
    """Checks a signed token. Only RS256 and ES256, and only with the keys of the issuer in the access file: the token itself has no say in it."""

    def __init__(self, issuer: str, audience: str, keys: str, name_claim: str = "sub", role_claim: str = "role", clock: Callable[[], float] = time.time) -> None:
        if not keys.startswith("https://") and "://" in keys:
            raise ValueError("identity: the address of the keys must begin with https://")
        self._issuer, self._audience, self._where, self._name, self._role, self._clock = issuer, audience, keys, name_claim, role_claim, clock
        self._keys: dict[str, dict[str, Any]] = {}
        self._fetched, self._lock = float("-inf"), threading.Lock()

    def _load(self, unknown: bool) -> None:
        age = time.monotonic() - self._fetched
        if self._keys and age < (30 if unknown else KEEP_KEYS):  # a wrong name of a key must not make us ask again and again
            return
        if self._where.startswith("https://"):
            with urllib.request.urlopen(self._where, timeout=10) as reply:
                raw = reply.read(MOST)
        else:
            raw = Path(self._where).read_bytes()
        self._keys, self._fetched = {str(k.get("kid", "")): k for k in json.loads(raw)["keys"]}, time.monotonic()

    def person(self, token: str) -> Person:
        try:
            return self._person(token)
        except NotKnown:
            raise
        except Exception as problem:  # noqa: BLE001 - whatever cannot be read is not signed
            raise NotKnown("the token does not hold") from problem

    def _person(self, token: str) -> Person:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
        from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

        head, body, signature = token.split(".")
        header = json.loads(_part(head))
        kid = str(header.get("kid", ""))
        with self._lock:
            self._load(False)
            if kid not in self._keys:
                self._load(True)
            key = self._keys[kid]
        signed, mark = f"{head}.{body}".encode(), _part(signature)
        if header.get("crit") or key.get("use", "sig") != "sig" or key.get("alg", header.get("alg")) != header.get("alg"):
            raise NotKnown("this kind of signature is not accepted")
        if header.get("alg") == "RS256" and key["kty"] == "RSA":
            public = rsa.RSAPublicNumbers(_number(key["e"]), _number(key["n"])).public_key()
            if public.key_size < 2048:
                raise NotKnown("the key is too short")
            public.verify(mark, signed, padding.PKCS1v15(), hashes.SHA256())
        elif header.get("alg") == "ES256" and key["kty"] == "EC" and key["crv"] == "P-256" and len(mark) == 64:
            curve = ec.EllipticCurvePublicNumbers(_number(key["x"]), _number(key["y"]), ec.SECP256R1()).public_key()
            curve.verify(encode_dss_signature(int.from_bytes(mark[:32], "big"), int.from_bytes(mark[32:], "big")), signed, ec.ECDSA(hashes.SHA256()))
        else:
            raise NotKnown("this kind of signature is not accepted")
        claims, now = json.loads(_part(body)), self._clock()
        audience = claims.get("aud")
        if claims.get("iss") != self._issuer or self._audience not in (audience if isinstance(audience, list) else [audience]):
            raise NotKnown("the token is for another place")
        if not claims["exp"] + LEEWAY > now or claims.get("nbf", 0) > now + LEEWAY:
            raise NotKnown("the token is out of date")
        name, role = claims[self._name], claims.get(self._role)
        if not isinstance(name, str) or not name or (self._name == "email" and claims.get("email_verified") is False):
            raise NotKnown("the token names nobody")
        return Person(name, role if isinstance(role, str) else None)


class Access:
    def __init__(self, path: str | Path) -> None:
        raw = yaml.safe_load(Path(path).read_text("utf-8")) or {}
        if set(raw) - {"people", "identity"} or not raw:
            raise ValueError(f"{path}: give people, identity or both, and nothing else")
        self._people = []
        for name, about in (raw.get("people") or {}).items():
            if set(about) - {"key_sha256", "role"} or len(str(about.get("key_sha256", ""))) != 64:
                raise ValueError(f"{path}: {name} needs key_sha256, made with `python -m behest_gate key`, and may have a role")
            self._people.append((about["key_sha256"].lower(), Person(str(name), about.get("role"))))
        login = raw.get("identity")
        self._login = Login(**login) if login else None

    def person(self, credential: str) -> Person:
        given, found = hashlib.sha256(credential.encode()).hexdigest(), None
        for known, person in self._people:
            if secrets.compare_digest(known, given):
                found = person
        if found is not None:
            return found
        if self._login is not None and credential.count(".") == 2:
            return self._login.person(credential)
        raise NotKnown("this key is not known")
