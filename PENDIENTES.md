# Pendientes

## Seguridad de la autoactualización

La verificación sha256 (rama `feature/verificacion-sha256`) solo detecta descargas cortadas o dañadas. No impide que alguien haga pasar un exe falso como si fuera el publicado.

- [ ] **Terminar el paso a HTTPS.** Desde el launcher 1.3.0, `MU_SERVER_URL` y `API_URL` (en `const/config.py`) apuntan a `https://api.mucampana.com`. Falta cerrar el camino viejo: mientras `http://93.127.142.139` siga respondiendo, alguien en la misma red que el jugador (wifi pública, router comprometido) puede cambiar la respuesta de `/api/v2/launcher` y el exe descargado a la vez, con el sha incluido, a los launchers anteriores a 1.3.0.
  - Verificar que la API tenga `TRUST_PROXY=loopback` detrás del reverse proxy y `MU_SERVER_URL` con `https` en su `.env`.
  - Cuando no queden launchers anteriores a 1.3.0 en uso, cerrar el puerto HTTP directo de la API o redirigirlo a HTTPS.

- [ ] **Firmar los exe (code signing), opcional.** Protege incluso si alguien entra al VPS y reemplaza el exe, porque el launcher verificaría la firma y no solo el sha que da el mismo servidor. Además reduce los avisos de SmartScreen y del antivirus. Requiere comprar un certificado de firma de código.
