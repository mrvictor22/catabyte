# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Una sola persona: el dueño de esta Mac (desarrollador, varios proyectos y agentes de IA en paralelo). La abre en dos momentos: con apuro, cuando el disco está casi lleno y necesita saber qué borrar ya; y en revisiones tranquilas, para entender qué está creciendo.

## Product Purpose
Catabyte vigila el disco de la Mac, explica qué lo llena (por categoría, por carpeta y por crecimiento) y avisa antes de que se llene. Desde el 29-nov-2026 también libera espacio, pero solo borra lo que el usuario aprueba explícitamente. Éxito: recuperar espacio rápido y con confianza, sin borrar nunca algo que no se quería borrar.

## Positioning
Está hecha para la Mac de un desarrollador que usa agentes de IA: conoce sus categorías (Claude y agentes, dependencias, cachés de SDKs, Docker), detecta proyectos inactivos y transcripts viejos, y se puede consultar desde Claude Code por MCP.

## Operating Context
- App de barra de menú (`/Applications/Catabyte.app`) que arranca el servicio en Python y sirve el panel en `http://127.0.0.1:7878`, abierto en el navegador.
- Escaneo completo cada 6 h, medición de espacio libre cada 5 min, notificaciones de macOS.
- La app tiene Acceso total al disco; solo `group.com.apple.stocks` queda protegida.
- Herramientas MCP para Claude Code (`disk_status`, `cleanup_candidates`, `run_cleanup`, …).

## Capabilities and Constraints
- Panel de una sola página (`dashboard.html`) sin dependencias: HTML, CSS y JS, sin build ni CDN; solo escucha en 127.0.0.1.
- Datos: árbol del último escaneo (nodos ≥ 20 MB, hasta 60 hijos por carpeta y lo demás agrupado en «elementos pequeños»), historial de espacio libre, crecimiento entre escaneos, candidatos de limpieza y uso de Claude Code por cuenta.
- Limpieza: nada viene marcado de entrada. El usuario elige navegando el disco (carpetas, subcarpetas y archivos) más las sugerencias de Catabyte; todo se junta en una lista «Para borrar» que revisa antes de confirmar. En la revisión elige entre «Mover a la Papelera» (recuperable) o «Borrar definitivo». Los comandos de caché (npm, brew, uv…) se ejecutan igual en ambos casos.
- El servidor valida todo: el cliente manda ids o rutas, nunca comandos; hay rutas protegidas que no se pueden borrar.
- Idioma: español rioplatense (voseo).

## Evidence on Hand
Datos reales del disco del usuario vía la API local (`/api/status`, `/api/tree`, `/api/growth`, `/api/history`, `/api/latest`, `/api/clean/plan`). No inventar cifras ni ejemplos fuera de esos datos.

## Product Principles
1. Nunca borrar sin aprobación explícita del usuario, ítem por ítem.
2. Decir la verdad sobre el espacio: lo que se muestra es lo que se mide, y lo que se confirma es lo que se ejecuta.
3. Con apuro, lo urgente primero: cuánto queda, qué lo llena, qué se puede liberar.
4. Explicar en lenguaje llano qué es cada cosa y qué se pierde al borrarla.

## Accessibility & Inclusion
Sin requisitos específicos establecidos; respetar claro/oscuro del sistema, el teclado y el contraste.
