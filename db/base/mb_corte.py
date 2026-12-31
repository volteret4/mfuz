"""
Cortacircuitos para MusicBrainz (a través de mb_proxy).

mb_proxy ya reintenta cada petición (unos 8 min) antes de rendirse. Si además
reintenta el cliente (musicbrainzngs lo hace 8 veces y sin timeout), con
MusicBrainz caído cada consulta cuesta más de una hora y el script no termina
nunca. Aquí cada petición se hace una sola vez, con timeout, y tras MAX_FALLOS
seguidos se deja de llamar a MusicBrainz hasta que acabe la ejecución.

    corte = CorteMB()
    corte.instalar_en_musicbrainzngs()
    r = corte.get(url, headers=...)     # como requests.get
    corte.abierto       → ya no se le llama más
    corte.sin_respuesta → consultas de este hilo que no se pudieron hacer. Si
                          crece durante una búsqueda, que no haya resultado no
                          significa que no exista: hay que dejarla pendiente
    log.log(nivel_log(e), …) → WARNING si el fallo es del servicio (HTTP 5xx o
                          consulta omitida por el corte), ERROR si es otra cosa

Sirve para otro servicio con CorteMB(nombre="…"): lastfm-compat también depende
de mb_proxy y agota el timeout en cada consulta cuando el proxy está saturado.
"""
import http.client
import logging
import threading
import urllib.error

import requests

TIMEOUT = 600    # mb_proxy responde 504 a los 580 s
MAX_FALLOS = 3
logger = logging.getLogger(__name__)


def nivel_log(e) -> int:
    """
    Nivel con el que registrar una excepción de estas consultas. Que el servicio
    esté caído no es un error del script (lo buscado queda pendiente y el corte
    ya avisa una vez). Lo demás sí: proxy local parado, respuesta ilegible, bug…
    """
    return logging.WARNING if getattr(e, "servicio_caido", False) else logging.ERROR


def _caido(e):
    e.servicio_caido = True
    return e


class CorteMB:
    def __init__(self, max_fallos=MAX_FALLOS, timeout=TIMEOUT, nombre="MusicBrainz"):
        self.nombre = nombre
        self.max_fallos = max_fallos
        self.timeout = timeout
        self.fallos = 0
        self.abierto = False
        self._lock = threading.Lock()
        self._hilo = threading.local()

    @property
    def sin_respuesta(self) -> int:
        return getattr(self._hilo, "n", 0)

    def _comprobar(self) -> bool:
        """False si ya no hay que llamar (cuenta como consulta sin respuesta)."""
        if self.abierto:
            self._hilo.n = self.sin_respuesta + 1
        return not self.abierto

    def _bien(self):
        with self._lock:
            self.fallos = 0

    def _mal(self, motivo):
        self._hilo.n = self.sin_respuesta + 1
        with self._lock:
            self.fallos += 1
            if self.fallos >= self.max_fallos and not self.abierto:
                self.abierto = True
                logger.warning(f"{self.nombre} no responde ({self.fallos} fallos seguidos, el último: {motivo}): "
                               "no se le consulta más en esta ejecución")

    def get(self, url, **kw) -> requests.Response:
        """requests.get con timeout; lanza ConnectionError si el corte está abierto."""
        if not self._comprobar():
            raise _caido(requests.ConnectionError(f"{self.nombre} no responde: consulta omitida"))
        kw.setdefault("timeout", self.timeout)
        try:
            r = requests.get(url, **kw)
        except requests.RequestException as e:
            self._mal(type(e).__name__)
            raise
        if r.status_code >= 500:
            self._mal(f"HTTP {r.status_code}")
        else:
            self._bien()
        return r

    def instalar_en_musicbrainzngs(self):
        """Cambia la lectura HTTP de musicbrainzngs (sin timeout y con 8 reintentos)."""
        from musicbrainzngs import musicbrainz as mb

        def leer(opener, req, body=None, **_):
            if not self._comprobar():
                raise _caido(mb.NetworkError("MusicBrainz no responde: consulta omitida"))
            try:
                with opener.open(req, body, timeout=self.timeout) as f:
                    datos = f.read()
            except urllib.error.HTTPError as e:
                e.close()
                if e.code >= 500:
                    self._mal(f"HTTP {e.code}")
                    raise _caido(mb.NetworkError(f"HTTP {e.code}", e))
                self._bien()
                if e.code == 401:
                    raise mb.AuthenticationError(cause=e)
                raise mb.ResponseError(cause=e)
            except (OSError, http.client.HTTPException) as e:  # URLError y timeout son OSError
                self._mal(type(e).__name__)
                raise mb.NetworkError(cause=e)
            self._bien()
            return datos

        mb._safe_read = leer
