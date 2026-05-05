# LACIUDADQUESOMOS

Aplicacion de escritorio para calibrar un espacio interactivo con LIDAR, definir zonas de disparo y enviar eventos OSC.

## Stack

- Python 3.11+
- PySide6
- python-osc

## Funciones actuales

- Lienzo 2D para calibracion del espacio
- Limites configurables `min/max` en `X` e `Y`
- Zonas circulares guardables con `id`, `label`, `x`, `y` y `radio`
- Disparo OSC con patron `/dispara/{id}`
- Freeze global configurable en milisegundos
- Simulacion con raton para probar la interaccion sin hardware
- Guardado local de configuracion JSON

## Ejecutar con Conda

```powershell
conda env create -f environment.yml
conda run -n laciudadquesomos python -m app.main
```

O con el script incluido:

```powershell
.\run_app.ps1
```

Si prefieres doble clic en Windows:

```bat
run_app.bat
```

## Ejecutable Windows

Generar el `.exe` desde la env de conda:

```powershell
conda env update -f environment.yml
.\build_exe.ps1
```

Tambien puedes usar:

```bat
build_exe.bat
```

## Flujo basico

1. Ajustar los limites del espacio interactivo.
2. Mover el raton sobre el lienzo para obtener coordenadas.
3. Usar `Usar punto actual` para rellenar `X` e `Y` de una zona.
4. Crear o editar zonas disparadoras.
5. Configurar host/puerto OSC y el tiempo de freeze.
6. Probar disparos sobre el lienzo o con `Test zona`.

## Estado

Esta version deja lista la GUI de calibracion y el runtime OSC.
La lectura directa del `RPLIDAR A1M8-R1` sera la siguiente capa de integracion.
