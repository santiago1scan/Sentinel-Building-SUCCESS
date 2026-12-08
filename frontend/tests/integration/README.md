# Tests de Integración — Sentinel Frontend / Bridge / Backend

Esta carpeta contiene la suite dedicada de pruebas de integración separada de los unit tests (`src/**/*.test.*`).

## Estructura

- `bridge3Registration.contract.integration.test.jsx`:
  Prueba de integración **autocontenida** (sin Docker ni Firebase externo) sobre HTTP + SSE reales en `localhost`.
  Valida de punta a punta el flujo de registro de `bridge-3` (`NODE-FLOOR-3`) contra el código real del frontend (`BuildingDetailPage`, `PendingRegistrations`, `registrationsService`, `nodesService`, `httpClient`, `eventStream`, `authInterceptor`), incluyendo aprobación, rechazo, duplicado `409` y entrega única `410`.
- `bridge3Registration.docker.integration.test.jsx`:
  Prueba de integración **real con Docker** que:
  1. Levanta un nuevo contenedor Docker `sentinel-bridge-3` (sin token previo) heredando imagen, red `sentinel-net`, certificados TLS y config Firebase de `sentinel-bridge`.
  2. Solicita el registro desde `bridge-3` (`POST /api/registro` → `POST /registrations`).
  3. Monta `BuildingDetailPage` real del frontend conectado a `monolito-consulta` (`GET /registrations/stream` SSE) y aprueba la solicitud pulsando **Aprobar**.
  4. Hace que `bridge-3` recoja su token único (`GET /api/registro` → `GET /registrations/{id}` con `X-Poll-Secret`), aprovisione Mosquitto Dynamic Security y verifique `mqtt_connected["NODE-FLOOR-3"] === true`.
  5. Limpia el contenedor `sentinel-bridge-3` y elimina el nodo de prueba en `monolito-consulta`.
- `helpers/`:
  - `dockerBridge.js`: ciclo de vida Docker de `sentinel-bridge-3`.
  - `stackClients.js`: cliente HTTP, polling `waitForCondition`, resolución automática de token Firebase y limpieza de nodos.
  - `localRegistrationHarness.js`: servidor HTTP + SSE local que implementa el contrato exacto de `monolito-consulta`, `monolito-escucha` y `bridge-3`.

## Cómo ejecutar

### 1. Integración rápida (contrato HTTP + SSE real, sin Docker)

```bash
npm run test:integration
```

### 2. Integración real con Docker (`bridge-3` → `monolito-consulta` + `mosquitto` → Frontend)

Requisitos:
- Stack base corriendo (`docker compose up -d` en la raíz del repositorio, con `monolito-consulta`, `monolito-escucha`, `mosquitto` y `sentinel-bridge` activos).
- Credencial de administrador Firebase por cualquiera de estas dos vías:
  - **Opción A (token directo):**
    ```bash
    INTEGRATION_FIREBASE_ID_TOKEN="<id-token>" npm run test:integration:docker
    ```
  - **Opción B (login automático por email y contraseña usando `VITE_FIREBASE_API_KEY` de `.env`):**
    ```bash
    INTEGRATION_FIREBASE_EMAIL="admin@ejemplo.com" \
    INTEGRATION_FIREBASE_PASSWORD="tu-password" \
    npm run test:integration:docker
    ```

Variables opcionales para el modo Docker:
- `INTEGRATION_CONSULTA_URL` (por defecto `http://127.0.0.1:8090`)
- `INTEGRATION_ESCUCHA_URL` (por defecto `http://127.0.0.1:8089`)
- `INTEGRATION_BRIDGE3_PORT` (por defecto `8768`)
- `INTEGRATION_BRIDGE3_NODE_CODE` (por defecto `NODE-FLOOR-3`)
- `INTEGRATION_BRIDGE3_NODE_NAME` (por defecto `Nodo Piso 3 (Integración)`)
- `INTEGRATION_BUILDING_ID` / `INTEGRATION_ZONE_ID` (si se omiten, usa el primer edificio y primera zona existentes)
- `INTEGRATION_KEEP_NODE=1` (evita eliminar `NODE-FLOOR-3` al finalizar para inspección manual)
