# World Cup Predictor v23 PWA Mobile

Versión instalable como aplicación móvil mediante PWA.

## Qué añade

- `manifest.webmanifest`
- `service worker`
- iconos de app
- modo standalone / pantalla completa
- banner de instalación cuando el navegador lo permita
- rutas:
  - `/app-v23`
  - `/manifest.webmanifest`
  - `/sw.js`

## Abrir en el PC

```text
http://127.0.0.1:8000/app-v23
```

## Abrir desde el móvil en la misma WiFi

Arranca con:

```powershell
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Busca tu IP local:

```powershell
ipconfig
```

Y abre en el móvil:

```text
http://TU_IP_LOCAL:8000/app-v23
```

Ejemplo:

```text
http://192.168.1.34:8000/app-v23
```

## Instalar como app

### Android / Chrome

1. Abre la web.
2. Menú de Chrome.
3. `Añadir a pantalla de inicio` o `Instalar app`.

### iPhone / Safari

1. Abre la web en Safari.
2. Botón compartir.
3. `Añadir a pantalla de inicio`.

## Arrancar normal

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## Nota

La PWA necesita que el servidor esté encendido para calcular predicciones, porque las claves de API se quedan seguras en el backend.
