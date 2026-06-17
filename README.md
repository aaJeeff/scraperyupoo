# Scraper Yupoo

Scraper Python para catálogos Yupoo orientado a camisetas y productos deportivos.

## Uso principal

```powershell
python main.py --workers 4
```

## Descarga manual de álbumes

```powershell
python main.py --urls "https://minkang.x.yupoo.com/albums/12345"
```

Por defecto, las descargas manuales se guardan en:

```text
E:\tangoimagenes\_actualizaciones\YYYY-MM-DD\
```

También se puede usar un archivo de links:

```powershell
python main.py --urls-file links.txt
```

## Catálogo completo en carpeta de actualización

```powershell
python main.py --workers 4 --update-folder
```

## Herramientas auxiliares

- `dedupe_existing.py`: limpia duplicados de resolución ya descargados.
- `audit_titles.py`: audita títulos descargados para detectar Baby/Kids.
- `apply_audit.py`: aplica el reporte de auditoría.
- `migrate_seasons.py`: migra temporadas mal interpretadas.
- `migrate_teams.py`: normaliza carpetas de equipos usando alias seguros.

## Datos ignorados por Git

El repositorio no incluye imágenes, logs, progreso, hashes, reportes ni archivos locales. Esos datos viven fuera del código, principalmente en `E:\tangoimagenes`.
