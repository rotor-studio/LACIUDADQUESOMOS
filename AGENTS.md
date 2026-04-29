# AGENTS.md

## Proyecto

`LACIUDADQUESOMOS` es una aplicacion de escritorio para instalaciones interactivas.

Contexto actual:

- Un panel interactivo envia eventos numerados desde un `ESP8266`
- La aplicacion recibe esos eventos por red
- Cada evento dispara una salida `OSC`
- El destino principal es `MadMapper`, para lanzar o controlar secuencias de video
- La aplicacion debe incluir simulacion local para pruebas sin hardware

## Stack actual

- Python 3.11+
- PySide6 para GUI
- python-osc para salida OSC
- UDP para entrada de red

## Protocolo v1

### Entrada

- UDP
- Un datagrama por evento
- Carga util en texto plano
- Rango esperado: `1..40`
- Ejemplo:

```text
20
```

### Salida

- OSC con direccion dinamica
- Patron actual:

```text
/ruta/{numero}/{valor_aleatorio}
```

- Ejemplo:

```text
/ruta/20/4
```

- El valor aleatorio es configurable desde la GUI
- Rango inicial decidido para v1: `1..5`

## Funciones implementadas en v1

- Recepcion UDP configurable
- Emision OSC configurable
- Prefijo OSC configurable
- Rango aleatorio configurable
- Simulador manual `1..40`
- Simulador automatico secuencial
- Log de actividad
- Persistencia local de configuracion en JSON

## Estructura del repositorio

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

## Archivos clave

- `app/gui/main_window.py`: ventana principal, simulador, configuracion, log
- `app/network/udp_listener.py`: entrada UDP
- `app/osc_output/sender.py`: salida OSC
- `app/config/store.py`: carga y guardado de configuracion
- `app/models/settings.py`: modelo de configuracion

## Decisiones actuales

- No usar servidor web como pieza principal
- Priorizar una app de escritorio local para operacion en Windows
- Mantener la entrada del ESP8266 lo mas simple posible
- Dejar la simulacion integrada desde el primer momento
- Mantener carpetas separadas por responsabilidad

## Pendientes probables

- Validar integracion exacta con el patch real de MadMapper
- Anadir presets por escena o modo
- Empaquetado para Windows
- Modos de simulacion adicionales
- Posibles overrides por canal
