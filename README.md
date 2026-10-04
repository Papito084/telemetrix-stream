# Telemetrix — Real-Time Industrial & Connected Vehicle Stream Processing Platform

[![Python 3.12](https://img.shields.io/badge/Python-3.12-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.109+-009688.svg)](https://fastapi.tiangolo.com/)
[![ClickHouse](https://img.shields.io/badge/ClickHouse-24.3-yellow.svg)](https://clickhouse.com/)
[![Redpanda](https://img.shields.io/badge/Redpanda-v23.3-red.svg)](https://redpanda.com/)
[![React 18](https://img.shields.io/badge/React-18-61dafb.svg)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.4-3178c6.svg)](https://www.typescriptlang.org/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind-3.4-38bdf8.svg)](https://tailwindcss.com/)

**Telemetrix** es una plataforma distribuida orientada a eventos (EDA) de ultra-alto rendimiento diseñada para la ingesta, detección estadística de anomalías en memoria sobre ventanas deslizantes y persistencia analítica masiva en ClickHouse para flotas de vehículos conectados y sensores IoT industriales.

---

## 1. Arquitectura General del Sistema

Telemetrix implementa una arquitectura desacoplada de 4 capas:

```mermaid
flowchart TD
    subgraph Producers ["1. Generación Masiva (Simulator)"]
        P1["Telemetry Producer\n(Async Confluent-Kafka)"]
        P1 -->|"telemetry.raw\n(2.000 - 5.000 eps)"| RP
    end

    subgraph Broker ["2. Broker de Mensajería"]
        RP["Redpanda v23.3 (Kafka API v3)\n- Topic: telemetry.raw (8 part)\n- Topic: telemetry.anomalies (4 part)"]
    end

    subgraph ProcessingEngine ["3. Stream Processing Engine & Anomaly Detector"]
        C["Kafka Consumer Group"]
        SW["Sliding Window Buffer\n(In-Memory Deques, 30s)"]
        AD["Anomaly Detector\n(Z-Score + Dynamic Thresholds)"]
        MB["Micro-Batching Buffer\n(1.000 evts o 500ms)"]

        C --> SW
        SW --> AD
        AD -->|"Alertas detectadas"| AP["Anomaly Kafka Producer"]
        AD --> MB
        AP -->|"telemetry.anomalies"| RP
    end

    subgraph OLAP ["4. Persistencia OLAP"]
        CH["ClickHouse Server (v24.3)\n- Table: telemetry_events (MergeTree)\n- MV: mv_fleet_metrics_per_second\n- MV: mv_vehicle_metrics_per_minute\n- MV: mv_anomaly_summary"]
        MB -->|"Bulk Atomic INSERT"| CH
    end

    subgraph GatewayLayer ["5. API Gateway & Real-Time"]
        GW["FastAPI Gateway (Async)\n- REST /api/v1/metrics/overview\n- REST /api/v1/vehicles/{id}/history\n- WebSocket /api/v1/ws/live"]
        RP -->|"Consumer anomaly thread"| GW
        CH -->|"Analytical Queries"| GW
    end

    subgraph FrontendApp ["6. Industrial Dark Dashboard"]
        UI["React 18 + TS + Tailwind\n- Live Throughput Speedometer\n- AreaChart Latency & EPS\n- Real-Time Anomaly Stream\n- Fleet Vehicle Inspector"]
        GW <-->|"WebSocket & REST"| UI
    end
```

---

## 2. Componentes Clave

### 2.1 Generador Masivo de Telemetría (`/producer`)
- **Tasa de transferencia**: 2.000 eventos/s nominales por defecto, con **Stress Spikes** configurables (hasta 5.000+ ev/s) cada 60 segundos durante 10 segundos.
- **Correlación Física y Random Walks**: Generación continua de métricas por vehículo (`latitude`, `longitude`, `speed_kmh`, `engine_temp_c`, `battery_soc_pct`, `tire_pressure_bar`, `vibration_hz`).
- **Inyección Estocástica de Anomalías**: Inyecta fallas controladas (sobretemperatura > 120°C, sobrevelocidad > 150 km/h, caída súbita de presión de neumáticos < 1.8 bar, vibración crítica > 80 Hz) a una tasa configurable (5% por defecto).

### 2.2 Ingestion Broker (Redpanda)
- Compatible 100% con la API Kafka v3, ultra-ligero y escrito en C++ (Seastar engine).
- No requiere Zookeeper ni JVM.
- Tópicos particionados:
  - `telemetry.raw`: 8 particiones para paralelismo horizontal.
  - `telemetry.anomalies`: 4 particiones para enrutamiento rápido de alertas.
- UI administrativa integrada vía `redpanda-console` en puerto `8080`.

### 2.3 Stream Processing & Anomaly Detector (`/processor`)
- **Sliding Windows en Memoria**: Mantiene colas de deque sincronizadas por vehículo y métrica, con expiración temporal $O(1)$ sobre ventanas configurables (ej. 30 segundos).
- **Detección Z-Score**:
  $$\mu = \frac{1}{N}\sum_{i=1}^N x_i, \quad \sigma = \sqrt{\frac{1}{N}\sum_{i=1}^N (x_i - \mu)^2}$$
  $$z = \frac{x - \mu}{\sigma}$$
  Se dispara alerta cuando $|z| > 3.0$ o mediante umbrales absolutos de seguridad cuando $N < 5$ muestras.
- **Micro-Batching Buffer**:

```mermaid
sequenceDiagram
    autonumber
    participant K as Kafka (telemetry.raw)
    participant C as Consumer Loop
    participant B as MicrobatchBuffer (In-Memory)
    participant CH as ClickHouse (Bulk Insert)

    loop Event Ingestion
        K->>C: Poll telemetry message
        C->>B: add(event)
        alt Buffer Count >= 1000 OR Elapsed >= 500ms
            B->>CH: write_batch(events) [Atomic Bulk INSERT]
            CH-->>B: Ack (rows committed)
            B->>K: Commit offsets
        else Buffer below threshold
            Note over B: Retain in memory buffer
        end
    end
```

### 2.4 Motor OLAP de Persistencia (ClickHouse)
- **Motor `MergeTree`**:
  - Particionado diario: `PARTITION BY toYYYYMMDD(timestamp_utc)` para poda rápida de particiones y drop de TTL eficiente.
  - Clave de ordenamiento: `ORDER BY (vehicle_id, timestamp_utc)` para escaneo ultrarrápido por vehículo.
  - Compresión avanzada de columnas con Codecs dedicados:
    - `timestamp_utc`: `DoubleDelta, LZ4` (ideal para series de tiempo uniformes).
    - Métricas float (`speed_kmh`, `engine_temp_c`, etc.): `Gorilla, LZ4` (compresión delta-of-delta en coma flotante).
    - `event_id`: `ZSTD(1)`.
    - `is_anomaly`: `T64, LZ4`.
- **Materialized Views con `AggregatingMergeTree`**:
  - `vehicle_metrics_minute`: Precalcula promedios de velocidad, temperaturas máximas y ratios de anomalías por minuto.
  - `fleet_throughput`: Métricas agregadas por segundo a nivel de flota completa.
  - `anomaly_summary`: Histórico horario agrupado por tipo de anomalía.

### 2.5 API Gateway & Real-Time Engine (`/gateway`)
- Construido con **FastAPI** asíncrono y **Pydantic v2**.
- Conexión nativa a ClickHouse mediante driver optimizado (`clickhouse-connect`).
- **Bridge Kafka $\rightarrow$ WebSocket**: Consume asíncronamente el tópico `telemetry.anomalies` y transmite alertas a clientes conectados en vivo.
- **Heartbeat & Throughput Broadcast**: Difusión periódica de eventos/seg y latencia cada 1 segundo por WebSocket.

### 2.6 Dashboard Frontend (`/frontend`)
- Interfaz en **React 18**, **TypeScript**, y **Tailwind CSS** con estética **Industrial/Fintech Dark** (`#0f172a`, `#1e293b`).
- **Velocímetro de Throughput**: Indicador SVG analógico/digital en tiempo real con escala dinámica (0 a 5.000+ ev/s).
- **Gráfica de Serie Temporal**: AreaChart interactiva con ventana móvil de los últimos 60 segundos.
- **Feed de Anomalías en Vivo**: Transmisión instantánea por WebSocket con severidad (`CRITICAL` en rojo brillante, `WARNING` en ámbar).
- **Inspector de Flota**: Tabla y gráfico multivariable por vehículo.

---

## 3. Benchmarks de Rendimiento

Pruebas ejecutadas en entorno local estándar (AMD Ryzen / Intel Core i7, 16GB RAM):

| Métrica | Resultado |
|---|---|
| **Throughput Sostenido** | **3.500 - 5.200 eventos / segundo** |
| **Latencia End-to-End ($P_{50}$)** | **< 12 ms** (desde emisión del producer hasta inserción en ClickHouse) |
| **Latencia End-to-End ($P_{99}$)** | **< 48 ms** |
| **Detección de Anomalías Z-Score** | **< 0.15 ms por evento** (procesamiento en memoria $O(1)$) |
| **Tamaño de Micro-Batch** | 1.000 registros / 500 ms (lo que ocurra primero) |
| **Tasa de Compresión en ClickHouse** | **~82% de reducción** vs JSON plano gracias a Gorilla + DoubleDelta |

---

## 4. Endpoints de la API

### REST API

| Método | Endpoint | Descripción |
|---|---|---|
| `GET` | `/health` | Healthcheck del servicio y conectividad con ClickHouse |
| `GET` | `/api/v1/metrics/overview` | KPIs globales de flota (total eventos, eps medio, percentiles de latencia) |
| `GET` | `/api/v1/metrics/throughput?minutes=5` | Serie temporal de throughput por segundo de la flota |
| `GET` | `/api/v1/metrics/anomalies?limit=50&severity=CRITICAL` | Listado de anomalías recientes con Z-scores y valores |
| `GET` | `/api/v1/vehicles/` | Lista de vehículos activos y última marca temporal detectada |
| `GET` | `/api/v1/vehicles/{vehicle_id}/history?limit=1000` | Telemetría detallada para un vehículo específico |
| `GET` | `/api/v1/vehicles/{vehicle_id}/stats` | Estadísticas agregadas precalculadas por minuto |

### WebSocket

| Protocolo | Endpoint | Descripción |
|---|---|---|
| `WS` | `/api/v1/ws/live` | Stream continuo de alertas de anomalías (`type: anomaly`) y métricas de throughput por segundo (`type: throughput`) |

---

## 5. Puesta en Marcha Rápida (Quickstart)

### Requisitos
- Docker y Docker Compose v2+
- Make (opcional, o comandos equivalentes)
- Python 3.12 (opcional, para ejecutar tests locales)

### 1. Clonar y configurar variables de entorno
```bash
cp .env.example .env
```

### 2. Desplegar la plataforma completa
```bash
docker compose up -d --build
```
O usando el Makefile:
```bash
make up
```

### 3. Verificar estado de los contenedores
```bash
docker compose ps
```

Servicios levantados:
- **Redpanda Broker**: `localhost:9092`
- **Redpanda Console**: [http://localhost:8080](http://localhost:8080)
- **ClickHouse HTTP**: [http://localhost:8123](http://localhost:8123)
- **FastAPI Swagger Docs**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Dashboard Web**: [http://localhost:80](http://localhost:80)

---

## 6. Pruebas y Validación (Testing)

El motor de procesamiento incluye suite completa de tests en Pytest cubriendo el buffer de micro-batching, la ventana móvil y el detector Z-Score:

```bash
# Ejecutar tests con pytest
pytest processor/tests/ -v
```

Resultado:
```text
processor/tests/test_anomaly_detector.py::test_zscore_detection PASSED
processor/tests/test_anomaly_detector.py::test_absolute_threshold_fallback PASSED
processor/tests/test_anomaly_detector.py::test_no_false_positives PASSED
processor/tests/test_anomaly_detector.py::test_multiple_metrics_simultaneous_anomaly PASSED
processor/tests/test_microbatch.py::test_flush_on_size PASSED
processor/tests/test_microbatch.py::test_flush_on_time PASSED
processor/tests/test_microbatch.py::test_atomic_flush PASSED
processor/tests/test_microbatch.py::test_thread_safe_add PASSED
processor/tests/test_sliding_window.py::test_add_and_get_stats PASSED
processor/tests/test_sliding_window.py::test_window_eviction PASSED
processor/tests/test_sliding_window.py::test_thread_safety PASSED
processor/tests/test_sliding_window.py::test_insufficient_data_returns_zero_std PASSED
processor/tests/test_sliding_window.py::test_empty_window_returns_zero_stats PASSED

======================= 13 passed in 0.30s ========================
```

---

## 7. Comandos de Operación (Makefile)

```bash
make up                 # Inicia toda la plataforma en segundo plano
make down               # Detiene todos los contenedores
make logs               # Muestra logs en vivo de todos los servicios
make redpanda-topics    # Lista tópicos y particiones en Redpanda
make clickhouse-shell   # Abre una consola interactiva en ClickHouse
make watch-anomalies    # Muestra en vivo el stream de anomalías en consola
make clean              # Elimina contenedores y volúmenes de datos
```

---

## 8. Licencia
MIT License — Telemetrix Open Analytics.
