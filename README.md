# Music-Fuzzy (mfuz)

Aplicación de escritorio (PyQt6) para buscar, explorar y ampliar tu colección de música, organizada en pestañas: búsqueda, juego de adivinar canciones, discos nuevos, conciertos, estadísticas y playlists.

**[Instalación](#instalación)** · **[Uso](#uso)** · [Documentación](https://volteret4.github.io/docs/proyectos/mfuz/)

## Instalación

Necesitas Python 3 y un escritorio gráfico.

```bash
git clone --depth 1 https://github.com/volteret4/mfuz.git && cd mfuz
```

```bash
pip install -r requirements.txt
```

```bash
cp config/config_example.yml config/config.yml
```

Edita `config/config.yml` con tus rutas y tus claves. Cómo conseguir cada clave y crear la base de datos está en la [documentación de instalación](https://volteret4.github.io/music-fuzzy-doc/instalacion/).

## Uso

```bash
python3 main.py config/config.yml
```

Cada pestaña es un módulo de la lista `modules` del fichero de configuración. Para quitar una, mueve su entrada a `modulos_desactivados`.

El uso de cada módulo, con capturas, está en [music-fuzzy-doc](https://volteret4.github.io/music-fuzzy-doc/aplicacion/).

La base que genera, `musica_local.sqlite`, la leen también otros proyectos, como [mapa_discos](https://github.com/volteret4/mapa_discos), [sellos-discograficos](https://github.com/volteret4/sellos-discograficos) o [lastfm_explorer](https://github.com/volteret4/lastfm_explorer).
