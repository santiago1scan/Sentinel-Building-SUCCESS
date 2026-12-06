# Guía completa de configuración y ejecución — Sentinel Building

Esta guía explica paso a paso cómo configurar todas las contraseñas, llaves, certificados y credenciales del proyecto, dónde se crean, dónde se colocan y cómo levantar el ecosistema completo (backend, broker MQTT, base de datos, bridges, simuladores, receptor del brigadista y frontend).

---

## 1. Requisitos previos

Antes de empezar, asegúrate de tener instalado y disponible:

- **Docker** y **Docker Compose v2** (`docker compose version`)
- **Node.js** (versión LTS reciente) y **npm** (para el panel web frontend)
- **OpenSSL** (`openssl version`) — *solo para generar contraseñas aleatorias; los certificados TLS del broker ya se generan automáticamente dentro de Docker*
- Una cuenta de Google con acceso a **[Firebase Console](https://console.firebase.google.com/)**

---

## 2. Mapa de contraseñas, llaves y credenciales

En este proyecto hay **4 tipos de credenciales**. Aquí está el resumen completo de qué es cada una, cómo se crea y en qué archivo va:

| Credencial / Variable | Tipo | Cómo se crea | Dónde se coloca | Obligatoria |
|---|---|---|---|---|
| `POSTGRES_PASSWORD` | Contraseña local | `openssl rand -hex 32` | `.env` (raíz) | Sí |
| `MQTT_ADMIN_PASSWORD` | Contraseña local | `openssl rand -hex 32` | `.env` (raíz) | Sí |
| `MQTT_CONSUMER_PASSWORD` | Contraseña local | `openssl rand -hex 32` | `.env` (raíz) | Sí |
| `FIREBASE_PROJECT_ID` y `FIREBASE_*` | Credenciales Firebase | Firebase Console (app Web) | `.env` (raíz) **y** `frontend/.env` (con prefijo `VITE_`) | Sí |
| `FIREBASE_ADMIN_EMAILS` | Lista de correos | Tu correo de Google (separados por coma si hay varios) | `.env` (raíz) | Sí |
| Certificados TLS (`ca.crt`, `server.crt`, `server.key`) | Certificados locales | Automático al ejecutar `docker compose up` (`mosquitto-certs-init`) | `backend/mosquitto/certs/` | Sí (automático) |
| `SENTINEL_NODE_TOKENS` | Tokens de nodos | Se generan al registrar y aprobar cada nodo en el sistema | `.env` (raíz) *(opcional en la 1.ª ejecución)* | No al inicio |
| `SENTINEL_MESH_KEY` / `SENTINEL_LORA_KEY` | Llaves simétricas LoRa/Mesh | Opcional: `openssl rand -hex 32` (tienen valor por defecto en desarrollo) | `.env` (raíz) | No (tienen default) |

> **Importante:** Los archivos `.env` de `backend/monolito-consulta/.env` y `backend/monolito-escucha/.env` **NO los usa Docker Compose**. Solo se usan si corres esos backends directamente con Python fuera de Docker. Para levantar el proyecto con Docker, toda la configuración del backend y simuladores va en el **`.env` de la raíz**, y la del panel web va en **`frontend/.env`**.

---

## 3. Cómo crear cada contraseña y credencial

### 3.1. Contraseñas locales (PostgreSQL y Mosquitto)

Genera **3 contraseñas distintas** ejecutando este comando 3 veces en tu terminal:

```bash
openssl rand -hex 32
```

Asigna cada salida a una variable distinta (guárdalas en un gestor de contraseñas):

1. **`POSTGRES_PASSWORD`**: contraseña del usuario de PostgreSQL (`POSTGRES_USER`, por defecto `admin`) para la base de datos `success`.
   - *Cómo se aplica:* PostgreSQL la toma al crear el volumen `postgres_data` la primera vez.
2. **`MQTT_ADMIN_PASSWORD`**: contraseña de la cuenta `admin` del broker Mosquitto (la usa `monolito-consulta` para crear y revocar clientes/roles de nodos).
   - *Cómo se aplica:* `docker compose up` ejecuta el init container `mosquitto-dynsec-init`, que crea `backend/mosquitto/data/dynamic-security.json` con el hash de esta contraseña.
   - *Ojo:* solo se inicializa si `dynamic-security.json` no existe. Si cambias `MQTT_ADMIN_PASSWORD` después, no se actualizará sola en el broker.
3. **`MQTT_CONSUMER_PASSWORD`**: contraseña de la cuenta `escucha-consumer` (definida en `MQTT_CONSUMER_USERNAME`) que usa `monolito-escucha` para suscribirse a la telemetría del broker.
   - *Cómo se aplica:* `docker compose up` ejecuta el init container `mosquitto-consumer-init` (`provision_consumer`), que crea o actualiza esa cuenta en Mosquitto automáticamente.

---

### 3.2. Credenciales de Firebase (autenticación del panel y bridges)

El inicio de sesión del panel web (`frontend`) y de los paneles de registro (`/login` y `/perfil` en `bridge`, `bridge-2` y `beta`) funciona con **Firebase Authentication (Google)**.



Estos 6 valores los vas a copiar en **dos archivos**:
- En el **`.env` de la raíz** (como `FIREBASE_*`).
- En **`frontend/.env`** (como `VITE_FIREBASE_*`).

Además, en el **`.env` de la raíz** define `FIREBASE_ADMIN_EMAILS` con el correo de Google con el que vas a iniciar sesión (si son varios, sepáralos por coma sin espacios extra):

```env
FIREBASE_ADMIN_EMAILS=tu-correo@gmail.com
```

> Al arrancar `monolito-escucha`, el script `seed_admin_users` inserta automáticamente los correos de `FIREBASE_ADMIN_EMAILS` en la tabla `app_user` con rol `admin`. Sin esto, podrás entrar al panel pero marcar alertas como atendidas responderá `403`.

---

### 3.3. Certificados TLS del broker Mosquitto

Mosquitto **solo escucha por el puerto `8883` con TLS** (no acepta conexiones sin cifrar ni anónimas).

- **No necesitas crearlos a mano**: al correr `docker compose up -d --build`, el contenedor `mosquitto-certs-init` ejecuta automáticamente `backend/mosquitto/gen-certs.sh` la primera vez y genera en `backend/mosquitto/certs/`:
  - `ca.crt` y `ca.key` (Autoridad Certificadora local de desarrollo)
  - `server.crt` y `server.key` (Certificado del broker válido para `localhost`, `mosquitto` y `127.0.0.1`)
- Si algún día necesitas incluir otro host o IP, agrega `MQTT_CERT_HOSTS=localhost,mosquitto,127.0.0.1,192.168.1.50` en el `.env` de la raíz antes del primer arranque (o después de borrar `backend/mosquitto/certs/*`).

---

### 3.4. Tokens de nodos (`SENTINEL_NODE_TOKENS`)

- **En la primera ejecución, déjalo vacío** (`SENTINEL_NODE_TOKENS=`).
- Los tokens de los nodos **no se inventan a mano**: los genera `monolito-consulta` cuando un nodo solicita registro y un administrador lo aprueba (ver **Sección 6**).
- Al aprobarse y entregarse el token, `monolito-consulta` guarda el hash en PostgreSQL y crea el usuario/ACL del nodo en Mosquitto automáticamente.
- El bridge guarda el token recibido en su volumen de datos. Si en algún momento quieres inyectar tokens ya existentes por entorno (o reprovisionar nodos existentes en Mosquitto), el formato en `.env` de la raíz es:
  ```env
  SENTINEL_NODE_TOKENS=NODE-FLOOR-1=tok_xxx,NODE-FLOOR-2=tok_yyy
  ```

---

### 3.5. Llaves opcionales de malla LoRa y brigadista

En `compose.yaml` existen dos llaves compartidas para los canales de respaldo:
- `SENTINEL_MESH_KEY` (por defecto `sentinel-mesh-shared-key`): autentica comunicación entre `bridge` y `bridge-2` en `lora-mesh-net`.
- `SENTINEL_LORA_KEY` (por defecto `sentinel-simulator-shared-key`): firma HMAC de alertas LoRa entre los bridges y `brigadist-receiver`.

Para correr en local puedes omitirlas (usarán los valores por defecto). Si deseas personalizarlas, agrégalas al `.env` de la raíz con valores generados con `openssl rand -hex 32`.

---

## 4. Configurar los archivos `.env`

### 4.1. Archivo `.env` de la raíz

Desde la raíz del repositorio:

```bash
cp .env.example .env
```

Abre `.env` y complétalo con tus valores (asegúrate de **vaciar** el ejemplo de `SENTINEL_NODE_TOKENS` en la primera ejecución):

```env
# --- Base de datos PostgreSQL ---
POSTGRES_DB=success
POSTGRES_USER=admin
POSTGRES_PASSWORD=<pega_contraseña_generada_1>

# --- Broker MQTT (Mosquitto TLS) ---
MQTT_ADMIN_PASSWORD=<pega_contraseña_generada_2>
MQTT_CONSUMER_USERNAME=escucha-consumer
MQTT_CONSUMER_PASSWORD=<pega_contraseña_generada_3>

# --- Tokens de nodos (vacío en la primera ejecución) ---
SENTINEL_NODE_TOKENS=

# --- Firebase Authentication (backends, bridges y beta) ---
FIREBASE_PROJECT_ID=<projectId_de_firebase>
FIREBASE_ADMIN_EMAILS=<tu_correo_google@gmail.com>
FIREBASE_API_KEY=<apiKey_de_firebase>
FIREBASE_AUTH_DOMAIN=<authDomain_de_firebase>
FIREBASE_STORAGE_BUCKET=<storageBucket_de_firebase>
FIREBASE_MESSAGING_SENDER_ID=<messagingSenderId_de_firebase>
FIREBASE_APP_ID=<appId_de_firebase>

# --- Opcional: llaves LoRa/Mesh (si no las pones usan valores por defecto) ---
# SENTINEL_MESH_KEY=<llave_opcional>
# SENTINEL_LORA_KEY=<llave_opcional>
```

### 4.2. Archivo `frontend/.env`

```bash
cp frontend/.env.example frontend/.env
```

Abre `frontend/.env` y pega los mismos 6 valores de tu app web de Firebase:

```env
# Backend de consulta (monolito-consulta)
VITE_API_URL=http://localhost:8090

# Monolito de escucha: stream de alertas en vivo (SSE)
VITE_ESCUCHA_URL=http://localhost:8089

# Firebase Authentication
VITE_FIREBASE_API_KEY=<apiKey_de_firebase>
VITE_FIREBASE_AUTH_DOMAIN=<authDomain_de_firebase>
VITE_FIREBASE_PROJECT_ID=<projectId_de_firebase>
VITE_FIREBASE_STORAGE_BUCKET=<storageBucket_de_firebase>
VITE_FIREBASE_MESSAGING_SENDER_ID=<messagingSenderId_de_firebase>
VITE_FIREBASE_APP_ID=<appId_de_firebase>
```

---

## 5. Levantar el proyecto completo

### Paso 1 — Levantar infraestructura, backends y simuladores (Docker)

Desde la raíz del repositorio, ejecuta:

```bash
docker compose up -d --build
```

Todo el arranque está automatizado en `compose.yaml` y es idempotente (funciona en Linux, macOS y Windows, sin necesidad de ejecutar `./bootstrap.sh`). En orden, Docker Compose hace:
1. **`mosquitto-certs-init`**: genera los certificados TLS en `backend/mosquitto/certs/` (si no existen) y termina.
2. **`mosquitto-dynsec-init`**: inicializa `backend/mosquitto/data/dynamic-security.json` con `MQTT_ADMIN_PASSWORD` (si no existe) y termina.
3. **`mosquitto`**: levanta el broker MQTT sobre TLS (`8883`) y espera a estar `healthy`.
4. **`mosquitto-consumer-init`**: crea o actualiza la cuenta `escucha-consumer` con `MQTT_CONSUMER_PASSWORD` y termina.
5. Levanta el resto de servicios:
   - `success_db` (PostgreSQL)
   - `monolito_escucha` (ejecuta migraciones Alembic, siembra el edificio demo `Sentinel Building` con Piso 1 y Piso 2, y siembra los correos de `FIREBASE_ADMIN_EMAILS` en `app_user`)
   - `monolito_consulta`
   - `sentinel-bridge` (Piso 1, `NODE-FLOOR-1`)
   - `sentinel-bridge-2` (Piso 2, `NODE-FLOOR-2`)
   - `sentinel-simulator` (genera lecturas cada 30 s hacia los bridges)
   - `sentinel-beta` (simulación Beta)
   - `sentinel-brigadist` (receptor LoRa del brigadista)

### Paso 2 — Verificar que los servicios estén sanos

```bash
docker compose ps
```

`success_db` y `sentinel-mosquitto` deben aparecer como `healthy`, y el resto como `Up`.

Prueba rápida de endpoints:

```bash
curl http://localhost:8089/health     # monolito-escucha -> 200 OK
curl http://localhost:8090/health     # monolito-consulta -> 200 OK
curl -i http://localhost:8090/nodes   # debe responder 401 (protegido por Firebase)
```

> Si `/nodes` responde **`503`**, significa que `FIREBASE_PROJECT_ID` está vacío en el `.env` de la raíz.

### Paso 3 — Levantar el Frontend (panel web)

En otra terminal:

```bash
cd frontend
npm install
npm run dev
```

Abre **[http://localhost:5173](http://localhost:5173)** e inicia sesión con Google usando el correo que pusiste en `FIREBASE_ADMIN_EMAILS`.

---

## 6. Registrar los nodos para activar el flujo completo de datos

En una base de datos recién creada todavía no hay nodos aprobados, así que los bridges no tienen token para publicar a `monolito-escucha` / Mosquitto. Al arrancar, `monolito-escucha` ya creó automáticamente:
- Edificio: **Sentinel Building** (`building_id = 1`)
- Zonas: **Zona piso 1** (`zone_id = 1`) y **Zona piso 2** (`zone_id = 2`)

Para registrar cada nodo:

1. Abre el panel del **Bridge Piso 1** en [http://localhost:8766](http://localhost:8766):
   - Ve a `/login` e inicia sesión con tu cuenta de Google.
   - Ve a `/perfil` y envía la solicitud de registro para `NODE-FLOOR-1` (edificio `1`, zona `1`).
2. En el **Frontend principal** ([http://localhost:5173](http://localhost:5173)), verás la solicitud pendiente de registro: **apruébala** seleccionando la zona correspondiente.
3. El bridge recogerá el token automáticamente (se entrega una sola vez), se creará su cuenta en Mosquitto y comenzará a enviar telemetría.
4. Repite el mismo proceso para el **Bridge Piso 2** en [http://localhost:8767](http://localhost:8767) (`NODE-FLOOR-2`, edificio `1`, zona `2`).
5. *(Opcional)* Si vas a usar la **Simulación Beta** ([http://localhost:8782](http://localhost:8782)), también puedes iniciar sesión y registrar sus nodos desde su sección `/perfil`.

---

## 7. Accesos y puertos de todos los servicios

También puedes abrir el archivo local `accesos.html` directamente en tu navegador para ver los enlaces rápidos y el estado en vivo de los paneles principales.

| Servicio | URL / Puerto | Descripción |
|---|---|---|
| **Frontend (Panel Admin)** | `http://localhost:5173` | Gestión de edificios, zonas, nodos, alertas y métricas |
| **Bridge Piso 1 (`NODE-FLOOR-1`)** | `http://localhost:8766` | Gráficas locales del nodo, `/login` y `/perfil` (registro) |
| **Bridge Piso 2 (`NODE-FLOOR-2`)** | `http://localhost:8767` | Segundo bridge independiente y malla LoRa con Bridge 1 |
| **Simulador de escenarios** | `http://localhost:8790` | Panel para inyectar anomalías (fuego, sismo, falla de energía) |
| **Simulación Beta** | `http://localhost:8782` (UI) / `8792` (API) | Simulación con dos bridges, cola de pendientes y respaldo LoRa |
| **Receptor del Brigadista** | `http://localhost:8993` (UI) / `9200` (UDP) | Mini-panel de alertas recibidas por radio LoRa |
| **Monolito Escucha (API)** | `http://localhost:8089` | Ingesta de telemetría y stream SSE de alertas |
| **Monolito Consulta (API)** | `http://localhost:8090` | API REST del panel y registro de nodos |
| **Mosquitto (MQTT TLS)** | `localhost:8883` | Broker MQTT (solo TLS + autenticación) |
| **PostgreSQL** | `127.0.0.1:5432` | Base de datos `success` |

---

## 8. Comandos útiles del día a día

```bash
# Ver logs en vivo de cualquier servicio
docker compose logs -f monolito-escucha
docker compose logs -f monolito-consulta
docker compose logs -f bridge
docker compose logs -f simulator

# Detener todo conservando base de datos y volúmenes
docker compose stop

# Volver a levantar (sin borrar datos)
docker compose up -d

# Reconstruir imágenes tras cambios de código
docker compose up -d --build

# Verificar seguridad TLS y ACL del broker Mosquitto (requiere: pip install "paho-mqtt>=2.1,<3")
set -a; . ./.env; set +a
python3 backend/mosquitto/verify_dynsec.py --host localhost --port 8883 --cafile backend/mosquitto/certs/ca.crt
```

### Cómo reiniciar todo desde cero (borrando datos)

Si necesitas limpiar completamente la base de datos, los bridges y el broker para empezar de cero:

```bash
# 1. Detiene y elimina contenedores y volúmenes (PostgreSQL, bridges, beta, brigadista)
docker compose down -v

# 2. (Solo si también quieres regenerar contraseñas/cuentas de Mosquitto)
rm -rf backend/mosquitto/data/dynamic-security.json

# 3. (Solo si también quieres regenerar certificados TLS)
rm -rf backend/mosquitto/certs/*

# 4. Vuelve a preparar y levantar todo automáticamente
docker compose up -d --build
```

---

## 9. Solución de problemas frecuentes

| Problema | Causa probable | Cómo resolverlo |
|---|---|---|
| `Define MQTT_ADMIN_PASSWORD en el .env de la raíz` | Falta la variable o no creaste `.env` en la raíz | Copia `.env.example` a `.env` y completa las contraseñas |
| `GET http://localhost:8090/nodes` responde `503` | `FIREBASE_PROJECT_ID` está vacío en el `.env` de la raíz | Complétalo en `.env` y ejecuta `docker compose up -d` |
| Inicias sesión en `localhost:5173` pero dice que no tienes permisos (`403`) | Tu correo de Google no está en `FIREBASE_ADMIN_EMAILS` | Agrégalo en `.env`, ejecuta `docker compose up -d` y verifica que `monolito-escucha` haya corrido `seed_admin_users` |
| Al marcar una alerta como atendida responde `403` (`no verified email registered in app_user`) | Cambiaste `FIREBASE_ADMIN_EMAILS` después de iniciar el contenedor | Ejecuta `docker compose exec monolito-escucha python -m scripts.seed_admin_users` |
| Error de autenticación en Mosquitto tras cambiar `MQTT_ADMIN_PASSWORD` | `backend/mosquitto/data/dynamic-security.json` conserva la contraseña anterior | Si estás en desarrollo, borra `backend/mosquitto/data/dynamic-security.json` y vuelve a ejecutar `docker compose up -d` |
| El frontend muestra error de configuración de Firebase | Faltan variables `VITE_FIREBASE_*` en `frontend/.env` | Completa `frontend/.env` y reinicia `npm run dev` |
| No aparecen lecturas en el panel | Los nodos `NODE-FLOOR-1` / `NODE-FLOOR-2` aún no han sido registrados y aprobados | Sigue la **Sección 6** para registrarlos desde `/perfil` y aprobarlos en el panel |
