# Diagnóstico: causa raíz del problema de paginación

## El problema real

El scraper usaba `/search/album?page=N` como única fuente de productos.
Esta URL es la **función de búsqueda de álbumes** de Yupoo, no el catálogo principal.
Yupoo limita esa vista a ~5 páginas visibles (los primeros ~580 productos),
aunque el catálogo real tenga miles de álbumes.

## Cómo está organizado el catálogo real

minkang.x.yupoo.com tiene dos niveles:

  /categories                     ← página raíz con todas las categorías
  /categories/680719              ← "Premier League" (categoría principal)
    /categories/720293?isSubCate=true   ← "LFC" (subcategoría)
    /categories/720294?isSubCate=true   ← "M-U" (subcategoría)
    ...
  /categories/680717              ← "La Liga"
    /categories/718622?isSubCate=true   ← "Real Madrid"
    ...

Dentro de cada subcategoría hay álbumes (`/albums/XXXXXXX`) paginados.

## Estrategia correcta (la que implementa el nuevo catalog.py)

1. Scrapear /categories → obtener todas las categorías y subcategorías
2. Para cada subcategoría → scrapear todas sus páginas (?page=N)
3. De cada página → extraer links /albums/XXXXXXX
4. Deduplicar y encolar para descarga

Esto garantiza acceso a los 7000+ productos reales.
