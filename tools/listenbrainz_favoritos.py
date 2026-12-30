"""Favoritos en ListenBrainz (marcar y quitar): en Last.fm track.love exige cuenta Pro desde dic. 2026.

El token sale de LISTENBRAINZ_TOKEN o de config/config.yml («listenbrainz: token:»).
"""
import os
import re
import unicodedata
from pathlib import Path

import requests

API = "https://api.listenbrainz.org/1/"


class ErrorFavoritos(Exception):
    """El mensaje es para enseñárselo al usuario."""


def _token() -> str:
    token = os.environ.get("LISTENBRAINZ_TOKEN")
    if not token:
        try:
            import yaml
            cfg = yaml.safe_load((Path(__file__).resolve().parents[1] / "config" / "config.yml").read_text()) or {}
            token = (cfg.get("listenbrainz") or {}).get("token")
        except OSError:
            pass
    if not token:
        raise ErrorFavoritos("Falta el token de ListenBrainz (listenbrainz: token: en config/config.yml)")
    return token


def _llama(metodo, ruta, **kw):
    try:
        r = requests.request(metodo, API + ruta, headers={"Authorization": f"Token {_token()}"}, timeout=30, **kw)
        r.raise_for_status()
        return r.json() if r.content else {}
    except (requests.RequestException, ValueError) as e:
        raise ErrorFavoritos(f"ListenBrainz: {e}") from e


def _norm(s) -> str:
    s = unicodedata.normalize("NFKC", s or "").casefold()
    return re.sub(r"[\W_]+", "", s) or s.strip()


def marcar(artista: str, titulo: str) -> None:
    mbid = _llama("GET", "metadata/lookup/", params={"artist_name": artista, "recording_name": titulo}).get("recording_mbid")
    if not mbid:
        raise ErrorFavoritos(f"«{artista} - {titulo}» no está en MusicBrainz")
    _llama("POST", "feedback/recording-feedback", json={"recording_mbid": mbid, "score": 1})


def _favoritas():
    usuario = _llama("GET", "validate-token").get("user_name")
    if not usuario:
        raise ErrorFavoritos("El token de ListenBrainz no es válido")
    desde = 0
    while True:
        d = _llama("GET", f"feedback/user/{usuario}/get-feedback",
                   params={"score": 1, "count": 1000, "offset": desde, "metadata": "true"})
        yield from d.get("feedback") or []
        desde += 1000
        if desde >= int(d.get("total_count") or 0):
            return


def quitar(artista: str, titulo: str) -> None:
    """Busca la canción en la propia lista: así se quita justo la que está marcada, esté o no en MusicBrainz."""
    buscada = (_norm(artista), _norm(titulo))
    for f in _favoritas():
        md = f.get("track_metadata") or {}
        if (_norm(md.get("artist_name")), _norm(md.get("track_name"))) == buscada:
            ids = {k: f[k] for k in ("recording_mbid", "recording_msid") if f.get(k)}
            _llama("POST", "feedback/recording-feedback", json={**ids, "score": 0})
            return
    raise ErrorFavoritos(f"«{artista} - {titulo}» no está entre tus favoritas de ListenBrainz")
