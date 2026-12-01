<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/logo-oscuro.svg">
    <img src="assets/brand/logo-claro.svg" alt="Catabyte" width="420">
  </picture>
</p>

# Catabyte

Monitor de disco para macOS, pensado para quien programa con agentes de IA. Mide, avisa y explica qué llena el disco; **solo borra lo que vos aprobás, ítem por ítem**. El disco se ve como un plano catastral: cada carpeta es un lote que podés marcar para liberar.

La interfaz está en español. Requiere macOS 13 o posterior; el .zip del release es para Mac con Apple Silicon (en Intel, instalala desde el código).

## Instalar

### La app armada

1. Bajá `Catabyte-<versión>.zip` del [último release](https://github.com/mrvictor22/catabyte/releases/latest), descomprimilo y mové `Catabyte.app` a Aplicaciones.
2. Abrila. No está notarizada por Apple, así que la primera vez macOS la bloquea: andá a Ajustes → Privacidad y seguridad y tocá «Abrir igualmente». También podés destrabarla desde la terminal con `xattr -dr com.apple.quarantine /Applications/Catabyte.app`.
3. El servicio corre con el `python3` de macOS. Si no tenés las Command Line Tools, macOS te ofrece instalarlas; si no, corré `xcode-select --install`.

Para quitarla: «Salir de Catabyte» en su menú y arrastrá la app a la Papelera. Tus datos quedan en `~/.catabyte`.

### Desde el código

```bash
git clone https://github.com/mrvictor22/catabyte.git
cd catabyte
bash install.sh
```

Eso compila, firma e instala `/Applications/Catabyte.app`: un ícono en la barra de menú con los GB libres que arranca el servicio (`catabyte.py daemon`) como proceso hijo, sirve el panel en <http://127.0.0.1:7878> y se abre sola al iniciar sesión (Ajustes → General → Ítems de inicio). También deja el comando `~/bin/catabyte`. Necesita `swiftc` y `python3` (`xcode-select --install`). Firma con tu certificado «Apple Development» si existe; sin él firma ad-hoc y macOS olvida los permisos en cada reinstalación.

Para quitarla: `bash uninstall.sh`. `bash install.sh --zip` arma el .zip del release sin instalar nada.

## Qué hace

| Pieza | Qué es |
|---|---|
| **Panel** | Barra del disco por colores (qué categoría consume qué), mapa de cuadritos navegable (clic para entrar, Esc para subir, vista de tabla), qué creció en 6 h / 24 h / 7 d, gráfico de espacio libre, candidatos de limpieza con el comando listo para copiar y panel de Claude Code por cuenta. |
| **Lotes a liberar** | El panel es un plano del disco: tabla + mapa de lotes de la carpeta actual (entrás a subcarpetas con ›, clic en el mapa o las migas). **Nada viene marcado**: marcás carpetas o archivos con su casilla, o tocás «Marcar» en una sugerencia de Catabyte; lo aprobado se raya y se numera en el mapa, la tabla y la lista «Lotes a liberar» (se guarda aunque recargues). «Revisar y borrar…» muestra todo y te deja elegir **Mover a la Papelera** (recuperable) o **Borrar definitivo** (pide confirmar). Los comandos de caché (npm, brew, uv…) se ejecutan igual en ambos casos. Bitácora en `~/.catabyte/limpieza.log`. |
| **Alertas** | Notificaciones de macOS: poco espacio (< 15 %), crítico (< 7 %), caída rápida (≥ 5 GB/h: lanza un escaneo y te dice qué carpeta fue), carpeta que crece ≥ 10 GB en un día, y pronóstico de disco lleno en menos de 7 días. |
| **Barra de menú** | GB libres siempre visibles; ▲ naranja en aviso, ■ rojo en crítico. |
| **CLI** | `catabyte status`, `catabyte top ~/dev_projects`, `catabyte growth -H 6`, `catabyte clean`, `catabyte claude`, `catabyte scan`, `catabyte open`. |
| **MCP para Claude Code** | Herramientas `disk_status`, `top_consumers`, `growth`, `cleanup_candidates`, `claude_code_usage`, `scan_now`, `recent_alerts` y `run_cleanup` (sugerencias y/o rutas, Papelera por defecto; sin `confirm: true` solo muestra qué haría). |

### Conectarlo a Claude Code

```bash
claude mcp add --scope user catabyte -- /usr/bin/python3 /Applications/Catabyte.app/Contents/Resources/catabyte.py mcp
```

Si usas varias cuentas de Claude Code (varios `CLAUDE_CONFIG_DIR`), repite el comando con `CLAUDE_CONFIG_DIR=<carpeta>` delante para cada una. Después puedes preguntarle a Claude Code «¿qué se está comiendo mi disco?».

## Categorías

Están pensadas para la Mac de alguien que programa con agentes de IA:

- **Claude y agentes IA** — `~/.claude*`, `.claude-mem`, `.codex`, `.gemini`, `.windsurf`, `.kiro`, `.devin`, `.engram`, `orca`, `gsd-workspaces`, la app de Claude y los scratchpads de `/private/tmp/claude-<uid>`.
- **Proyectos** — `~/dev_projects` y las carpetas de trabajo sueltas en `~`.
- **Dependencias y builds** — cualquier `node_modules`, `.venv`, `Pods`, `.next`, `build`, `dist`, `.dart_tool`… dentro de proyectos.
- **Cachés y SDKs** — npm, bun, yarn, pnpm, pub-cache, CocoaPods, Homebrew, Xcode (DerivedData, simuladores), Android SDK, `~/Library/Caches`.
- **Docker, VMs y CI** — Docker Desktop, Colima, OrbStack, Lima y los `actions-runner-*`.
- **Video y media** — `Movies`, `Music`, `Pictures`, `DaVinci Resolve Media`, HeyGen, Hyperframes.
- **Apps y sus datos** — `~/Library`, `/Applications`.
- **Documentos, descargas y backups** — Desktop, Documents, Downloads, Papelera, iCloud Drive y las carpetas `backups-*` o `*-backup*`.
- **Sistema y otros** — lo usado que no se pudo o no se quiso escanear (macOS, otros usuarios, carpetas sin permiso).

Para mover una carpeta de categoría o cambiar umbrales, edita `~/.catabyte/config.json` (se relee solo cada 5 minutos):

```json
{
  "warn_free_pct": 15,
  "crit_free_pct": 7,
  "drop_gb_per_hour": 5,
  "growth_gb_per_day": 10,
  "extra_rules": { "mis-videos": "media", "respaldos": "docs" },
  "skip": []
}
```

Categorías válidas: `claude`, `proyectos`, `deps`, `caches`, `docker`, `media`, `apps`, `docs`.

## Permisos de macOS (importante)

Los permisos se le dan a **Catabyte**, no a python: como el servicio es hijo de la app, macOS le atribuye a ella todo lo que lee.

- **Acceso total al disco**: macOS nunca lo pregunta, así que Catabyte abre una ventana al arrancar si le falta (y queda el ítem «⚠︎ Falta Acceso total al disco…» en su menú y el botón «Dar acceso» en el panel). Se activa en Ajustes → Privacidad y seguridad → Acceso total al disco. Al detectarlo, Catabyte reinicia el servicio y vuelve a escanear sola.
- **Escritorio, Documentos, Descargas, discos externos**: macOS los pregunta a nombre de Catabyte la primera vez que el escaneo llega ahí (con Acceso total al disco no hace falta).
- **Notificaciones**: diálogo nativo al primer arranque; salen como «Catabyte» y al tocarlas abren el panel. Si las desactivaste, el menú muestra «⚠︎ Notificaciones desactivadas…».

Sin esos permisos todo funciona, pero las carpetas que no se pueden leer se suman a «Sistema y otros».

## Detalles

- Solo librería estándar de Python; sin dependencias. Pruebas de la limpieza (con un HOME falso): `python3 -m unittest -v test_catabyte`.
- Limpieza segura por diseño: el panel solo manda ids de sugerencias y rutas; el servidor vuelve a validar todo justo antes de borrar. Nada fuera de `~`, sin enlaces en la ruta, y nunca: iCloud Drive y carpetas sincronizadas (`Library/Mobile Documents`, `Library/CloudStorage`), la fototeca, Mail, Mensajes, llaveros, `.ssh`, `.gnupg`, `.catabyte`. Las carpetas base (`Library`, `Downloads`, `dev_projects`, `.claude*`, `.cache`…) no se borran enteras, sí lo de adentro. Los comandos salen de `CLEAN_ACTIONS` en `catabyte.py`: Docker solo borra caché de build e imágenes sin nombre (nunca volúmenes) y los simuladores solo los obsoletos.
- Datos en `~/.catabyte/` (SQLite con 45 días de escaneos y 90 de muestras, log en `daemon.log`).
- Mide el espacio libre cada 5 min (instantáneo) y hace el escaneo completo cada 6 h con prioridad baja de CPU y disco.
- Los tamaños son espacio real en disco (bloques), así que archivos dispersos como `Docker.raw` cuentan por lo que de verdad ocupan.
- El panel solo escucha en `127.0.0.1`.

## Logo

Un plano catastral de 8 lotes (8 lotes = 1 byte) con el lote aprobado rayado y numerado, igual que en el panel. Original en Affinity: `assets/brand/catabyte.af`; la tipografía es JetBrains Mono Bold (OFL).

## Licencia

MIT. Ver [LICENSE](LICENSE).
