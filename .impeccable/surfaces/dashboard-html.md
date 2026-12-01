---
version: 1
slug: "dashboard-html"
primary_target: "dashboard.html"
related_targets: []
---

# Panel de Catabyte (dashboard.html)

Modo: Operate. Usuario único, dueño de la Mac; la abre con apuro (disco casi lleno) o para revisar con calma. Tarea: saber cuánto queda y qué lo llena, y liberar espacio aprobando cada cosa. Restricciones: página local sin dependencias ni CDN, claro y oscuro del sistema, teclado, español con voseo; el servidor valida todo lo que se borra.

## Direction contract

THESIS: El disco como plano catastral: cada carpeta es un lote medido por su superficie y lo que aprobás liberar se raya. Rechaza la utilidad oscura con gráfico solar y botón azul de «limpiar todo», y cualquier cosa pre-marcada.

OWN-WORLD: Papel de agrimensura (#eef0ea; de noche, tinta profunda con papel como texto) y tinta de deslinde #1d2b36 en bordes de 1 px sin sombras difusas ni radios grandes. Cabecera y encabezados de tarjeta de tinta. Nueve tintas de zonificación contenidas, una por categoría. Cifras, rutas y cotas en ui-monospace. El rayado diagonal de tinta y el número de lote en círculo quedan reservados a lo aprobado.

STORY: Ve cuánto queda y si es crítico, qué categoría lo llena y desde cuándo cae. Entra a carpetas por la tabla o por el mapa y marca lotes; nada viene marcado. Las sugerencias se marcan con un botón. «Lotes a liberar» suma y lleva a la revisión, donde elige Papelera o definitivo. Con calma lee crecimiento, historial y alertas.

FIRST VIEWPORT: Cabecera de tinta con Catabyte y host, espacio libre en mono grande con chip de nivel, línea de 7 días con el inicio de la caída marcado, y «Escanear ahora». Franja de categorías (barra y leyenda). Zona de trabajo en tres columnas: tabla con casillas, tamaño, proporción y › (440 px); mapa de lotes sincronizado (flexible); columna de 340 px con «Lotes a liberar» (lista numerada, total y «Revisar y borrar…») y «Sugerencias de Catabyte». Crecimiento asoma abajo.

FORM: Plano catastral, candidato 1 de 7 de mi lista (pick), seed:889736822d513691. Gesto: rayado diagonal más número de lote sobre lo aprobado, en el mapa, la tabla y la lista.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

## Decisiones abiertas
- El explorador solo conoce nodos ≥ 20 MB del último escaneo; lo menor aparece agrupado y no se puede marcar.
