# LACIUDADQUESOMOS

Aplicacion de escritorio para recibir eventos numerados `1..40` por UDP, convertirlos en mensajes OSC y simular disparos locales para pruebas con MadMapper.

## Stack

- Python 3.11+
- PySide6
- python-osc

## Entrada v1

- Protocolo: UDP
- Formato: texto plano con un numero entre `1` y `40`
- Ejemplo:

```text
20
```

## Salida OSC v1

- Patron: `/ruta/{numero}/{valor_aleatorio}`
- Ejemplo:

```text
/ruta/20/4
```

## Funciones incluidas

- Puerto UDP configurable
- Host y puerto OSC configurables
- Prefijo de ruta configurable
- Rango aleatorio configurable
- Simulador manual `1..40`
- Simulador automatico secuencial
- Log de eventos
- Guardado local de configuracion JSON

## Ejecutar

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m app.main
```

## Estructura

```text
app/
  config/
  gui/
  models/
  network/
  osc_output/
  simulator/
  utils/
assets/
docs/
presets/
tests/
```

## Prueba rapida

Enviar un paquete UDP local:

```bash
echo "20" | nc -4u -w0 127.0.0.1 5005
```

Con la app abierta, eso disparara un mensaje OSC segun la configuracion activa.
