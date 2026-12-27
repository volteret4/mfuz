#!/usr/bin/env bash
# Despliega la instantánea de musica_local.sqlite que Syncthing (carpeta
# "mfuzz-db", receive-only) trae desde el PC a la ruta que montan :ro los
# contenedores de tumtumpa, y reinicia los que la usan.
#
# Va por cron una vez al día. Solo actúa (y solo entonces reinicia nada) si
# la instantánea es más nueva que la desplegada, lleva unos minutos quieta
# (Syncthing terminó) y pasa quick_check.
#
#   mfuzz_db_deploy.sh            pasada normal (cron)
#   mfuzz_db_deploy.sh --esperar EPOCH
#                                 espera hasta 20 min a que llegue la instantánea
#                                 exportada en EPOCH y la despliega (lo lanza el
#                                 atuin script "mfuzz_db" tras exportar en el PC)
#
# Se usa un enlace duro + mv: Syncthing no reescribe el contenido sobre el
# archivo, sino que renombra uno nuevo encima, así que el enlace conserva la
# versión anterior intacta sin ocupar otro 1 GB (solo fecha y permisos se
# cambian en sitio, y esos sí se ven en los dos nombres). Los contenedores montan el archivo
# (no la carpeta) y siguen viendo el inodo viejo hasta reiniciarse.
set -euo pipefail

REPO=/home/pepe/contenedores/tumtumpa
ORIGEN="$REPO/data/mfuzz-db/musica_local.sqlite"
DESTINO="$REPO/services/sellos-discograficos/musica_local.sqlite"
QUIETA_MIN=5

log() { echo "$(date '+%F %T') $*"; }

edad() { echo $(( $(date +%s) - $(stat -c %Y "$ORIGEN") )); }

if [ "${1:-}" = "--esperar" ]; then
    # $2 = mtime (epoch) de la instantánea recién exportada en el PC; Syncthing
    # la conserva. Basta con 60 s quieta: quien lo lanza sabe que va en camino.
    QUIETA_MIN=1
    exportada=${2:?falta la fecha de la exportación}
    for _ in $(seq 120); do
        [ -f "$ORIGEN" ] && [ "$(stat -c %Y "$ORIGEN")" -ge "$exportada" ] && [ "$(edad)" -ge 60 ] && break
        sleep 10
    done
    # Si el contenido no cambió, Syncthing solo actualiza fecha y permisos sobre
    # el mismo archivo (y por el enlace duro, también en DESTINO)
    if [ "$(stat -c %i "$ORIGEN")" = "$(stat -c %i "$DESTINO")" ]; then
        log "pepecono ya tenía esta versión de la db: nada que desplegar"
        exit 0
    fi
fi

[ -f "$ORIGEN" ] || { log "no existe $ORIGEN"; exit 0; }
# Ya desplegada (mismo inodo) o hay algo más reciente (actualizar_db.py sync
# sube por rsync directamente a DESTINO conservando la fecha)
if ! [ "$ORIGEN" -nt "$DESTINO" ]; then
    [ "${1:-}" = "--esperar" ] && log "no llegó ninguna instantánea nueva en 20 min"
    exit 0
fi

if [ "$(edad)" -lt $((QUIETA_MIN * 60)) ]; then
    log "instantánea nueva, esperando a que Syncthing termine ($(edad)s)"
    exit 0
fi

if ! nice -n 19 ionice -c 3 python3 - "$ORIGEN" <<'EOF'
import sqlite3, sys
con = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro&immutable=1", uri=True)
sys.exit(0 if con.execute("PRAGMA quick_check").fetchone()[0] == "ok" else 1)
EOF
then
    log "❌ la instantánea no pasa quick_check: se mantiene la copia actual"
    exit 1
fi

ln -f "$ORIGEN" "$DESTINO.tmp"
mv -f "$DESTINO.tmp" "$DESTINO"
log "✅ desplegada instantánea del $(date -r "$ORIGEN" '+%F %T')"

# Contenedores (en marcha) con un bind mount de ese archivo
for id in $(docker ps -q); do
    if docker inspect -f '{{range .Mounts}}{{.Source}}{{"\n"}}{{end}}' "$id" | grep -qxF "$DESTINO"; then
        log "   ↻ $(docker restart "$id" | xargs docker inspect -f '{{.Name}}')"
    fi
done
