---
name: Catabyte
description: Panel local que mide el disco de la Mac como un plano catastral y libera solo lo que el dueño aprueba, lote por lote.
colors:
  paper: "#eef0ea"
  sheet: "#f7f8f4"
  sheet-2: "#e3e6dd"
  line: "#c9cec4"
  ink: "#1d2b36"
  ink-2: "#4f5d67"
  on-head-2: "#a9b8c2"
  crit: "#c62d1f"
  warn: "#f2d16b"
  good: "#2e7d32"
  grow: "#b8402f"
  shrink: "#2f6aa8"
  focus: "#2f6aa8"
  c0: "#7fb069"
  c1: "#d98f7a"
  c2: "#f2d16b"
  c3: "#c8a25a"
  c4: "#6bb5b0"
  c5: "#a893cc"
  c6: "#6e9ccf"
  c7: "#dd7461"
  c8: "#aeb4aa"
  dark-paper: "#111a21"
  dark-sheet: "#17222b"
  dark-sheet-2: "#1f2c36"
  dark-line: "#2c3a45"
  dark-ink: "#e4e8e1"
  dark-ink-2: "#a3b0ba"
  dark-rule: "#4b5c68"
  dark-head: "#0b1217"
  dark-focus: "#6f9fd6"
typography:
  display:
    fontFamily: "ui-monospace, \"SF Mono\", SFMono-Regular, Menlo, monospace"
    fontSize: "46px"
    fontWeight: 700
    lineHeight: 1
    letterSpacing: "-0.02em"
  headline:
    fontFamily: "ui-monospace, \"SF Mono\", SFMono-Regular, Menlo, monospace"
    fontSize: "30px"
    fontWeight: 700
    lineHeight: 1
  title:
    fontFamily: "-apple-system, BlinkMacSystemFont, \"SF Pro Text\", \"Helvetica Neue\", sans-serif"
    fontSize: "12px"
    fontWeight: 700
    letterSpacing: "0.07em"
  body:
    fontFamily: "-apple-system, BlinkMacSystemFont, \"SF Pro Text\", \"Helvetica Neue\", sans-serif"
    fontSize: "13.5px"
    fontWeight: 400
    lineHeight: 1.45
  label:
    fontFamily: "-apple-system, BlinkMacSystemFont, sans-serif"
    fontSize: "11px"
    fontWeight: 600
    letterSpacing: "0.06em"
  figure:
    fontFamily: "ui-monospace, \"SF Mono\", SFMono-Regular, Menlo, monospace"
    fontSize: "12px"
    fontWeight: 600
    fontFeature: "\"tnum\""
rounded:
  none: "0px"
  xs: "3px"
  sm: "4px"
  md: "5px"
  lot-number: "9px"
  pill: "99px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "24px"
components:
  button:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "8px 14px"
  button-hover:
    backgroundColor: "{colors.sheet-2}"
  button-ink:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
    rounded: "{rounded.md}"
    padding: "11px"
  button-danger:
    backgroundColor: "{colors.crit}"
    textColor: "#ffffff"
    rounded: "{rounded.md}"
    padding: "11px"
  button-sm:
    padding: "5px 10px"
    rounded: "{rounded.md}"
  level-chip-crit:
    backgroundColor: "{colors.crit}"
    textColor: "#ffffff"
    rounded: "{rounded.pill}"
    padding: "4px 10px"
  level-chip-warn:
    backgroundColor: "{colors.warn}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    padding: "4px 10px"
  lot-number:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
    rounded: "{rounded.lot-number}"
    height: "18px"
    padding: "0 4px"
  panel-header:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
    typography: "{typography.title}"
    rounded: "{rounded.none}"
    padding: "9px 12px"
  table-row:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    height: "36px"
    padding: "0 8px"
  lot-label-onpaper:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.none}"
    padding: "2px 5px"
---

# Design System: Catabyte

## Overview

**Creative North Star: "Plano catastral"**

El disco se lee como un plano de agrimensura: cada carpeta es un lote cuya superficie es su tamaño, cada categoría tiene su tinta de zonificación, y lo que el dueño aprueba liberar se raya en diagonal y recibe un número de lote. El papel es claro y apagado (de noche, tinta profunda con el papel como texto); los deslindes son líneas de tinta de 1 px; la cabecera y los encabezados de tarjeta son bloques de tinta llena. Todo lo que es medida (cifras, rutas, cotas, tamaños) va en monoespaciada con cifras tabulares.

La densidad es de instrumento: tabla, mapa y columna de lotes conviven en una sola pantalla de 1440 px, con filas de 36 px y paneles sin aire decorativo. El sistema no persuade: muestra lo medido y deja que el dueño marque. Nada aparece marcado de entrada; el rayado existe solo donde hubo una aprobación explícita.

Rechazos confirmados por la dirección: la utilidad oscura con gráfico solar y un botón azul de «limpiar todo», y cualquier elemento pre-marcado.

**Key Characteristics:**
- Papel de agrimensura y tinta de deslinde (#1d2b36) en bordes de 1 px.
- Nueve tintas de zonificación contenidas, una por categoría, siempre en el mismo orden de índice.
- Rayado diagonal más número de lote en círculo, reservados a lo aprobado, idénticos en mapa, tabla y lista.
- Cifras, rutas y cotas en ui-monospace tabular; el texto corrido en la fuente del sistema.
- Plano: sin sombras, profundidad por tinta llena contra papel.

## Colors

Papel verdoso apagado, una sola tinta azul-pizarra que hace de línea, texto y bloque, y nueve tintas de zonificación de saturación media que nunca compiten con la tinta.

### Primary
- **Tinta de deslinde** (`ink`): bordes de toda superficie (`--rule`), texto principal, cabecera (`--head`), encabezados de panel, botón de acción principal, número de lote y trazo del rayado. Es el único color estructural.

### Secondary
- **Tintas de zonificación** (`c0`–`c8`): una por categoría, en este orden fijo: c0 Claude y agentes IA, c1 Proyectos, c2 Dependencias y builds, c3 Cachés y SDKs, c4 Docker/VMs/CI, c5 Video y media, c6 Apps y sus datos, c7 Documentos/descargas/backups, c8 Sistema y otros. Rellenan la barra de categorías, la leyenda, los lotes del mapa, las barras de proporción y las muestras de sugerencias. c5–c7 se aclararon en claro para que la etiqueta de tinta #1d2b36 encima pase 4,5:1; toda tinta nueva tiene que cumplir lo mismo.

### Tertiary
- **Rojo de alerta** (`crit`): nivel crítico, botón «Borrar definitivo», errores de ejecución, punto actual de la línea de 7 días cuando el nivel no es ok.
- **Amarillo de aviso** (`warn`, igual a `c2`): nivel de aviso (siempre con texto de tinta), círculo del pico y rótulo de caída en la línea de 7 días, fondo tenue de avisos.
- **Verde de bien** (`good`): nivel ok y estado «listo» de un ítem limpiado.
- **Fondos con texto blanco** (`--crit-fill` #c62d1f, `--good-fill` #2e7d32): píldora de nivel, etiqueta de alerta y botón «Borrar definitivo». No cambian en oscuro (blanco ≥5:1); los `crit`/`good` aclarados del tema oscuro son solo para texto y marcas sobre fondo oscuro.
- **Crece / achica** (`grow`, `shrink`): deltas de crecimiento por categoría y carpeta.
- **Foco** (`focus`, #2f6aa8 en claro, `dark-focus` #6f9fd6 en oscuro): anillo de 2 px con 2 px de separación en todo control.

### Neutral
- **Papel** (`paper`): fondo de página y texto sobre bloques de tinta.
- **Hoja** (`sheet`): superficie de paneles, tabla y mapa.
- **Hoja 2** (`sheet-2`): encabezado de tabla y hover de fila o botón.
- **Línea fina** (`line`): divisores internos entre filas.
- **Tinta 2** (`ink-2`): texto secundario, metadatos, leyenda de marcas.
- **Tinta suave sobre cabecera** (`on-head-2`): metadatos dentro de la cabecera de tinta.
- **Oscuro** (`dark-*`): el tema oscuro invierte papel y tinta (`dark-paper` de fondo, `dark-ink` de texto) y lleva la cabecera a `dark-head`; las líneas pasan a `dark-rule`. Las tintas de zonificación bajan un punto de luz, y los lotes rotulan con tinta casi negra (#0d1418).

### Named Rules
**La Regla del Rayado Reservado.** El rayado diagonal (`repeating-linear-gradient(135deg, tinta 0 2px, papel 2px 7px)`) y el número de lote en círculo significan «aprobado para liberar» y nada más. Nunca como textura, fondo ni decoración.

**La Regla del Papel Fijo.** Sobre un lote rayado, las etiquetas van sobre papel #eef0ea con tinta #1d2b36 y borde de tinta en los dos temas: el rayado se lee igual de día que de noche.

**La Regla de una Tinta por Categoría.** El índice `cN` es el nombre de la categoría. Nunca reasignar un color a otra categoría ni usar una tinta de zonificación para un estado.

## Typography

**Display Font:** ui-monospace (con "SF Mono", Menlo)
**Body Font:** -apple-system (con BlinkMacSystemFont, "SF Pro Text", "Helvetica Neue")
**Label/Mono Font:** ui-monospace, con `font-variant-numeric: tabular-nums`

**Character:** La monoespaciada es la voz de la medida; la sans del sistema es la voz de las palabras. Lo grande es siempre una cifra.

### Hierarchy
- **Display** (700, 46px, 1; 32px en móvil): el espacio libre en la cabecera. Única cifra a ese tamaño.
- **Headline** (700, 30px, mono): el total «Para liberar» / «Liberado».
- **Title** (700, 12px, mayúsculas, 0.07em): encabezados de panel sobre tinta llena («Lotes a liberar», «Sugerencias de Catabyte»). Son el título del panel, no un rótulo sobre otro título.
- **Body** (400, 13.5px, 1.45): nombres, notas y explicaciones en lenguaje llano.
- **Label** (600, 11px, mayúsculas, 0.06em): encabezados de columna de la tabla y subtítulos de cuenta.
- **Figure** (600, 12px, mono tabular): tamaños en filas y listas; rutas y metadatos en mono 11px sin peso.

### Named Rules
**La Regla de la Cota.** Todo número, ruta, comando o fecha va en `--mono` tabular. Si se mide, es mono.

## Layout

Contenedor centrado de 1488 px máximo con 24 px de gutter lateral. Bajo la cabecera de tinta (padding vertical 18 px, flex que envuelve: marca, espacio libre, línea de 7 días de 240–420 px, acciones a la derecha), una franja de zonificación de 14 px con leyenda en grilla `auto-fill minmax(140px,1fr)`.

La zona de trabajo es una grilla de tres columnas: tabla `minmax(360px,440px)`, mapa flexible y columna lateral de 340 px, con gaps de 10/16 px. Tabla y mapa comparten la altura `clamp(420px, 100vh − 300px, 780px)`. Debajo, una grilla de dos columnas (gap 16 px) con crecimiento, historial, Claude y alertas.

Ritmo: 4 / 8 / 12 / 16 / 24 px; filas de tabla de 36 px; filas de lista con 9×12 px.

Responsivo: bajo 1180 px la columna lateral pasa abajo en dos columnas; bajo 760 px todo es una columna, la tabla toma `max-height: 60vh`, el mapa mínimo 280 px, la cifra de cabecera baja a 32 px, la leyenda a tres columnas sin deltas y se oculta la columna de proporción.

## Elevation & Depth

Sistema plano. La profundidad se construye con tinta llena contra papel (cabecera, encabezados de panel, botón principal) y con el borde de 1 px de tinta; el estado marcado de una fila es una mezcla de 7 % de tinta sobre la hoja. Los lotes del mapa se apilan solapando el borde (`margin: -1px`) como deslindes compartidos.

### Named Rules
**La Regla del Deslinde.** Las superficies se separan con línea de tinta de 1 px, nunca con sombra difusa. Un cierre de total usa una línea de 2 px.

## Shapes

Rectangular por defecto: paneles, tabla, mapa, lotes, barras y etiquetas sobre papel tienen esquina viva. Los controles llevan un redondeo mínimo (botones 5 px, segmentados 4 px, migas 3 px). Las dos únicas formas redondas son significativas: el número de lote en círculo (18 px, radio 9 px) y la píldora de nivel (radio 99 px). El sub-lote rayado dentro de un lote del mapa es un rectángulo anclado abajo a la derecha cuya área es proporcional a la fracción aprobada (lado × √f).

## Components

### Buttons
- **Shape:** esquina casi viva (5px), borde de tinta de 1 px, 600 13px.
- **Base:** hoja con texto de tinta; hover a `sheet-2`; deshabilitado a 50 % de opacidad.
- **Principal (`.ink`):** tinta llena con texto papel, para la acción que avanza («Revisar y borrar…», «Listo»); hover a `ink-2`.
- **Peligro (`.danger`):** rojo de alerta con texto blanco, solo para «Borrar definitivo». Requiere un segundo toque que cambia el texto a «Confirmar: borrar N».
- **Icono (`.icon`):** transparente sin borde, 4 px de padding (abrir ›, quitar ×, copiar).
- **Sobre cabecera:** papel sobre tinta («Escanear ahora»).

### Chips
- **Píldora de nivel (`.chip`):** solo en la cabecera, al lado del espacio libre; verde, amarillo con tinta o rojo según nivel. El mismo dibujo en 10.5px marca el nivel de cada alerta.
- **Número de lote (`.n`):** círculo de tinta con cifra mono 11px en papel; acompaña a todo lo aprobado en tabla, mapa y lista.

### Cards / Containers
- **Panel:** hoja con borde de tinta 1 px, esquina viva, encabezado de tinta llena con título en mayúsculas y contador mono a la derecha. Filas internas separadas con `line`.
- **Aviso:** hoja con borde de tinta, icono dibujado y texto; la variante de aviso mezcla 22 % de amarillo.

### Inputs / Fields
- **Casilla:** nativa de 15 px con `accent-color` de tinta. Nunca viene marcada.
- **Filas que no se pueden marcar:** en lugar de la casilla, una marca dibujada de 16 px en `ink-2`: candado = protegido, flecha de entrar = carpeta base (entrá y marcá lo de adentro), raya = fuera de la carpeta personal. Una leyenda `.why` sobre la tabla explica las marcas presentes.
- **Segmentado (`.seg`):** sobre encabezados de tinta, borde `on-head-2`, el activo en papel con texto de tinta.

### Navigation
- **Migas:** botones sin fondo, 600, subrayado en `line` que pasa a tinta en hover; el actual sin subrayado. Separador chevron dibujado; resumen mono a la derecha.

### Mapa de lotes (signature)
Treemap squarified sincronizado con la tabla. Cada lote rellena con su tinta de zonificación, borde `--lot-rule`, nombre 600 12px y tamaño mono 11px. Hover: contorno interior de 2 px. Aprobado: rayado con etiqueta sobre papel (`.onpaper`). Aprobado en parte: sub-lote rayado proporcional con número y tamaño. Filtrado: los demás a 25 %. Al aprobar, el rayado se dibuja de izquierda a derecha (`clip-path`, 0.22s `cubic-bezier(.16,1,.3,1)`), anulado con `prefers-reduced-motion`. Debajo, una escala de superficie y la clave «rayado = aprobado para liberar».

### Lotes a liberar (signature)
Lista numerada en el orden de aprobación con muestra rayada de 26 px, título, ruta mono, tamaño y quitar; total mono de 30 px tras una línea de 2 px; botón principal «Revisar y borrar…». La revisión ocurre en el mismo panel: Papelera (recuperable) o definitivo con doble confirmación, y luego el estado por ítem.

## Do's and Don'ts

### Do:
- **Do** separar toda superficie con borde de tinta de 1 px y esquina viva.
- **Do** usar el rayado diagonal y el número de lote en círculo solo sobre lo aprobado, igual en mapa, tabla y lista.
- **Do** poner cifras, rutas, comandos y fechas en `--mono` con cifras tabulares.
- **Do** colorear por categoría con `c0`–`c8` en su índice fijo y verificar 4,5:1 de la etiqueta de tinta sobre cada tinta.
- **Do** mostrar una marca dibujada (candado, entrar, raya) donde no se puede marcar, con su leyenda.
- **Do** dibujar los iconos como SVG de 16 px con trazo de 1.5 px.

### Don't:
- **Don't** pre-marcar nada ni ofrecer un «limpiar todo»: lo que se borra es solo lo aprobado ítem por ítem.
- **Don't** usar el rayado como textura o fondo decorativo.
- **Don't** usar sombras difusas ni radios grandes en contenedores; las únicas formas redondas son el número de lote y la píldora de nivel.
- **Don't** reasignar una tinta de zonificación a otra categoría ni a un estado.
- **Don't** usar `.chip` para etiquetas de lote: `.chip` es la píldora de nivel de la cabecera; sobre papel va `.onpaper`.
