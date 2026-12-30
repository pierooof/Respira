# Respira · dirección de arte

Estimación inicial con la rúbrica de `/awwwards` (no es una medición): Design ~6, Usability ~6, Creativity ~5, Content ~7.
Es una utilidad, no un portfolio: sin loader ni WebGL; el esfuerzo va a tipo, composición, color ligado al dato y un momento firma.

## Concept Card
- **Idea:** la página respira al ritmo del aire de Valencia. El estado del aire fija el color, el tempo y la amplitud de la respiración.
- **Metáfora:** pulmón. Aire bueno = respiración lenta y profunda (6,5 s); aire extremo = corta y somera (2,4 s).
- **Anclaje (no portable):** el nombre *Respira* + el EAQI de una ciudad concreta (19 barrios).
- **Momento firma:** al elegir un barrio, un círculo se infla desde el punto del clic hasta cubrir la pantalla («inhalar»); la ficha llega y el número gigante respira.
- **Emoción:** calma clara en 3 s: sé cómo está el aire sin leer nada.
- **Verbo de movimiento:** *inflar / soltar*. Todo lo pulsable se infla (escala desde el centro) y se suelta al salir.
- **Fotograma:** el EAQI en cuerpo gigante sobre un fondo teñido por el aire, junto a la silueta real de Valencia con sus 19 distritos coloreados.

## Sistema
- **Color ligado al dato:** una variable `--air` en `<html>` (color del nivel EAQI actual). Fondo = `color-mix(--air 13%, blanco)`; la tinta es siempre la misma (texto nunca en `--air`: el amarillo no pasa contraste). Rellenos con texto: `--on` por nivel (tinta o blanco, contraste ≥ 4,5).
- **Modo oscuro:** la misma fórmula sobre `#061418`.
- **Tipo:** Bricolage Grotesque variable (opsz, wdth, wght), autoalojada. Cifras en 700-800, estrechas y con tracking negativo; texto en 400.
- **Forma:** un solo radio (14 px) y las formas reales de los distritos.
- **Movimiento:** `--ease: cubic-bezier(.22,.8,.24,1)`; respiración = `transform: scale` en bucle por CSS, desfasada por barrio (onda a través del mapa); transición entre páginas con View Transitions (círculo desde el clic). Con `prefers-reduced-motion`: nada se mueve.
- **Silueta de Valencia en SVG** (límites oficiales del Ajuntament, CC BY 4.0) en lugar de Leaflet: sin teselas ni CDN, táctil y accesible (cada distrito es un enlace). `scripts/build_district_map.py` simplifica y proyecta el GeoJSON a `app/data/valencia_districts.json`. El municipio completo mide 1:2,4 (Albufera y pedanías), así que se recorta al casco urbano y una máscara difumina los bordes. La fuente tiene ≈11 km de resolución: varios distritos comparten valor, y el mapa lo muestra tal cual.
- **Mapa estático:** el mapa no se anima (ni entrada, ni respiración, ni onda): la respiración vive en la cifra gigante, el halo y el logo. Al apuntar o enfocar un distrito, un contorno de tinta lo resalta (un `<path>` aparte, para no reordenar el DOM) y el rótulo dice su nombre y valor. Los números van en una capa superior (nada los tapa) y se colocan con el polo de inaccesibilidad de cada distrito (polylabel), con el tamaño ajustado al hueco.
- **Sin JS para lo esencial:** mapa, cifras y animaciones son HTML + CSS. `app.js` solo guarda el origen del clic y rotula/resalta el distrito.

## Decisiones de QA
- **Reposo:** inicio, fichas y 404 respiran (cifra, halo y logo); el mapa es estático. Acceso y registro (formularios) se quedan quietos a propósito: el movimiento en un formulario distrae.
- **Foco en el mapa:** el contorno de tinta sobre el distrito (más legible que el rectángulo del navegador, que cubriría medio mapa en Pobles del Sud); la herramienta de QA lo marca como «sin foco visible» porque busca `outline`.
- **Hover de botones:** el relleno de tinta que se infla desde el centro (`.btn::before`) es el tratamiento; la herramienta de QA lo clasifica como «solo color» porque anima un pseudoelemento.
- **Enlace de salto:** es el primer foco de cada página («Saltar al contenido»); la herramienta de QA busca «skip» o `#main` en el texto, por eso lo marca como falso negativo.
