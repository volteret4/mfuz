"""pylast sobre lastfm_compat, el sustituto de la API de Last.fm (de pago para leer desde dic. 2026).

`red(...)` devuelve un pylast.LastFMNetwork normal cuyas lecturas van a LASTFM_API_URL (ListenBrainz, MusicBrainz
y las bases propias). Lo que escribe en la cuenta (favoritos, login) sigue yendo a Last.fm, que es quien la tiene.
"""
import os
import xml.etree.ElementTree as ET

import pylast
import requests

LASTFM_API_URL = os.environ.get("LASTFM_API_URL", "http://192.168.1.133:8770/2.0/")
ESPERA = 45   # s: si MusicBrainz va lento, el sustituto también

_ESCRITURAS = ("auth.", "track.love", "track.unlove", "track.scrobble", "track.updatenowplaying",
               "track.addtags", "track.removetag", "album.addtags", "album.removetag",
               "artist.addtags", "artist.removetag")
_descarga_original = pylast._Request._download_response


class RedSustituta(pylast.LastFMNetwork):
    """Las peticiones de esta red se desvían; las de cualquier otra red de pylast no se tocan."""


_albumes: dict = {}   # (artista, título) -> álbum, de la lista de favoritos


def _apunta_albumes(xml: bytes) -> None:
    for t in ET.fromstring(xml).iter("track"):
        _albumes[t.findtext("artist/name", "").lower(), t.findtext("name", "").lower()] = t.findtext("album/title", "")


def album_de(pista) -> str:
    """Álbum de una canción favorita, sin más consultas (track.get_album() hace una por canción)."""
    return _albumes.get((pista.artist.name.lower(), pista.title.lower()), "")


def _descarga(peticion):
    red_ = peticion.network
    metodo = peticion.params.get("method", "").lower()
    if not isinstance(red_, RedSustituta) or metodo.startswith(_ESCRITURAS):
        return _descarga_original(peticion)
    # Ni sesión ni firma: el sustituto no las necesita
    datos = {k: v for k, v in peticion.params.items() if k not in ("sk", "api_sig")}
    try:
        r = requests.post(LASTFM_API_URL, data=datos, timeout=ESPERA)
    except requests.RequestException as e:
        raise pylast.NetworkError(red_, e) from e
    if not r.content.lstrip().startswith(b"<"):
        raise pylast.WSError(red_, r.status_code, f"lastfm_compat contestó HTTP {r.status_code}")
    r.encoding = "utf-8"
    peticion._check_response_for_errors(r.text)
    if metodo == "user.getlovedtracks":
        _apunta_albumes(r.content)
    return r.text


pylast._Request._download_response = _descarga


def red(api_key, api_secret="", username="", session_key="") -> RedSustituta:
    """Red lista para leer, sin iniciar sesión (para escribir hace falta session_key)."""
    return RedSustituta(api_key=api_key or "", api_secret=api_secret or "",
                        username=username or "", session_key=session_key or "")
