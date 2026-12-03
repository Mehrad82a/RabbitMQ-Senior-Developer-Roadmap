# Day 10 — Delay Queue

> Postpone message processing using a consumer-less RabbitMQ delay holding queue, message TTL expiration, and dead-letter routing into the main task exchange.

---

# 🎯 Goal

This project demonstrates how to schedule tasks for delayed asynchronous execution in RabbitMQ using standard AMQP 0-9-1 primitives without installing external broker plugins.

P10 builds directly on the Dead Letter Exchange and Dead Letter Queue architecture from P09 and uses dead-lettering for **two distinct purposes** within the same topology:

1. **Workflow Scheduling (Delay Holding Queue → Main Task Queue)**:
   ```text
   tasks.delay.exchange
       |
       | routing_key=tasks.delay
       v
   tasks.delay.queue (No Consumer; message waits for TTL to expire)
       |
       | [TTL expires -> dead-lettered with reason=expired]
       v
   tasks.exchange (routing_key=tasks.process)
       |
       v
   tasks.queue
   ```

2. **Failure Isolation (Main Task Queue → Dead Letter Queue)**:
   ```text
   tasks.queue
       |
       | [Rejected with requeue=False -> dead-lettered with reason=rejected]
       v
   tasks.dlx (routing_key=tasks.failed)
       |
       v
   tasks.dlq
   ```

When `delay_seconds = 0`, the Producer publishes directly to `tasks.exchange` so the task enters `tasks.queue` immediately.

When `delay_seconds > 0`, the Producer publishes to `tasks.delay.exchange` with an AMQP per-message `expiration` property (in milliseconds). Once the TTL elapses in `tasks.delay.queue`, RabbitMQ automatically routes the message to `tasks.exchange` (`routing_key=tasks.process`), delivering it to `tasks.queue` for `TaskConsumer` to process.

---

# 🧠 What You Will Learn

- Understand how to combine **Time-To-Live (TTL)** and **Dead-Letter Routing (DLX)** to build a Delay Queue.
- Understand why a Delay Queue (`tasks.delay.queue`) must **never** have a consumer attached.
- Route immediate tasks (`delay_seconds=0`) directly to the main task exchange while routing delayed tasks (`delay_seconds > 0`) through the delay exchange.
- Format the AMQP 0-9-1 `BasicProperties.expiration` field as a millisecond string (`str(delay_seconds * 1000)`).
- Configure both `tasks-delay-policy` and `tasks-dead-letter-policy` through broker definitions (`rabbitmq/definitions.json`).
- Understand how RabbitMQ resolves conflicts when both a queue-level `message-ttl` policy and a per-message `expiration` exist (the smaller TTL always wins).
- Understand **FIFO Head-of-Line Blocking** when mixing different per-message TTLs in a single classic delay queue.
- Inspect multi-hop `x-death` header history when a delayed message expires into `tasks.queue` (`reason=expired`) and is later rejected into `tasks.dlq` (`reason=rejected`).
- Test application routing and validation decisions with Unit Tests.
- Test real RabbitMQ TTL expiration, dead-letter promotion, and head-of-line blocking with Integration Tests.

---

# 🏗️ Architecture

```text
                                   Client
                                     |
                          POST /tasks/create
                     (task_name, delay_seconds)
                                     |
                                     v
                                FastAPI API
                                     |
                                     v
                                TaskService
                                     |
                                     v
                                  Producer
                                     |
                 +-------------------+-------------------+
                 |                                       |
        delay_seconds == 0                      delay_seconds > 0
        (expiration=None)                 (expiration="<ms string>")
                 |                                       |
                 |                                       v
                 |                             tasks.delay.exchange
                 |                                       |
                 |                            routing_key=tasks.delay
                 |                                       |
                 |                                       v
                 |                               tasks.delay.queue
                 |                            (No Consumer attached;
                 |                             waits for TTL expiry)
                 |                                       |
                 |                              TTL expires (expired)
                 |                                       |
                 +-------------------+-------------------+
                                     |
                                     v
                              tasks.exchange
                                     |
                        routing_key=tasks.process
                                     |
                                     v
                                tasks.queue
                                     |
                                     v
                               TaskConsumer
                                     |
                                     v
                                TaskHandler
                                     |
                                     v
                           DefaultTaskProcessor
                                     |
                     +---------------+---------------+
                     |               |               |
                     v               v               v
                  Success       Transient        Permanent
                                 Failure          Failure
                     |               |               |
                     v               v               v
                basic_ack     First delivery:   basic_reject
                               basic_nack        requeue=False
                               requeue=True           |
                                     |                |
                                     v                |
                                Redelivery            |
                                     |                |
                                     v                |
                               Failure again          |
                                     |                |
                                     v                |
                               basic_reject           |
                               requeue=False          |
                                     |                |
                                     +-------+--------+
                                             |
                                             v
                                         tasks.dlx
                                             |
                                 routing_key=tasks.failed
                                             |
                                             v
                                         tasks.dlq
```

Docker Compose starts four services:

```text
rabbitmq
rabbitmq_setup
fastapi
worker
```

The `rabbitmq_setup` service imports `rabbitmq/definitions.json` containing both `tasks-dead-letter-policy` and `tasks-delay-policy` and then exits with code `0`.

---

# 📁 Project Structure

```text
p10_delay_queue/
├── app/
│   ├── api/
│   │   ├── __init__.py
│   │   ├── routes.py
│   │   └── schemas.py
│   ├── consumers/
│   │   ├── __init__.py
│   │   └── task_consumer.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── logger.py
│   │   ├── rabbitmq.py
│   │   └── topology.py
│   ├── producer/
│   │   ├── __init__.py
│   │   └── producer.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── contracts.py
│   │   ├── exceptions.py
│   │   ├── task_handler.py
│   │   ├── task_processor.py
│   │   └── task_service.py
│   ├── __init__.py
│   ├── main.py
│   └── worker.py
├── rabbitmq/
│   └── definitions.json
├── tests/
│   ├── README.md
│   ├── __init__.py
│   ├── conftest.py
│   ├── fakes/
│   │   ├── __init__.py
│   │   └── task_processors.py
│   ├── helpers/
│   │   ├── __init__.py
│   │   └── rabbitmq.py
│   ├── integration/
│   │   ├── __init__.py
│   │   ├── conftest.py
│   │   ├── test_delayed_message_delivery.py
│   │   ├── test_delayed_then_rejected_dead_letter.py
│   │   ├── test_head_of_line_blocking.py
│   │   ├── test_immediate_message_delivery.py
│   │   └── test_queue_ttl_delayed_delivery.py
│   └── unit/
│       ├── __init__.py
│       ├── test_producer.py
│       ├── test_task_consumer.py
│       ├── test_task_handler.py
│       ├── test_task_processor.py
│       ├── test_task_service.py
│       └── test_topology.py
├── .dockerignore
├── .env.example
├── .gitignore
├── docker-compose.yml
├── Dockerfile
├── rabbitmq.conf
├── requirements.txt
└── README.md
```

---

# 🚀 Quick Start

## 1. Open the P10 Directory

From the repository root:

```bash
cd part2_reliability_patterns/p10_delay_queue
```

## 2. Create the Environment File

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Linux or macOS:

```bash
cp .env.example .env
```

Set the RabbitMQ username and password in `.env`.

The application credentials must match the default RabbitMQ credentials:

```env
RABBITMQ_USER=your_rabbitmq_username
RABBITMQ_PASS=your_rabbitmq_password

RABBITMQ_DEFAULT_USER=your_rabbitmq_username
RABBITMQ_DEFAULT_PASS=your_rabbitmq_password
```

Do not commit `.env` or real credentials to Git.

The main environment settings are:

```env
# RabbitMQ Connection
RABBITMQ_HOST=rabbitmq
RABBITMQ_PORT=5672
RABBITMQ_USER=your_rabbitmq_username
RABBITMQ_PASS=your_rabbitmq_password
RABBITMQ_VIRTUAL_HOST=/

# RabbitMQ Default Credentials
RABBITMQ_DEFAULT_USER=your_rabbitmq_username
RABBITMQ_DEFAULT_PASS=your_rabbitmq_password
RABBITMQ_DEFAULT_VHOST=/

# Main Task Topology
TASK_EXCHANGE=tasks.exchange
TASK_QUEUE=tasks.queue
TASK_ROUTING_KEY=tasks.process

# Delay Topology
DELAY_EXCHANGE=tasks.delay.exchange
DELAY_QUEUE=tasks.delay.queue
DELAY_ROUTING_KEY=tasks.delay
MAX_DELAY_SECONDS=3600

# Dead-Letter Topology
DEAD_LETTER_EXCHANGE=tasks.dlx
DEAD_LETTER_QUEUE=tasks.dlq
DEAD_LETTER_ROUTING_KEY=tasks.failed

# Consumer
PREFETCH_COUNT=1

# Test Connection
RABBITMQ_TEST_HOST=localhost
RABBITMQ_TEST_PORT=5672
```

Application containers connect to RabbitMQ through `RABBITMQ_HOST=rabbitmq`.

Tests executed directly on the host connect through `RABBITMQ_TEST_HOST=localhost`.

## 3. Check the RabbitMQ Files

Ensure both mounted files exist before starting Docker Compose:

```text
rabbitmq.conf
rabbitmq/definitions.json
```

## 4. Start the Services

```bash
docker compose up --build -d
```

Check the service status:

```bash
docker compose ps -a
```

The expected state is:

```text
rabbitmq       running and healthy
rabbitmq_setup exited successfully with code 0
fastapi        running
worker         running
```

## 5. View Logs

```bash
docker compose logs -f rabbitmq
docker compose logs rabbitmq_setup
docker compose logs -f fastapi
docker compose logs -f worker
```

---

# 🌐 Access the Services

| Service | Address |
|---|---|
| FastAPI | `http://localhost:8000` |
| Swagger UI | `http://localhost:8000/docs` |
| RabbitMQ Management | `http://localhost:15672` |
| RabbitMQ AMQP | `localhost:5672` |

Sign in to RabbitMQ Management using the credentials configured in `.env`.

---

# 📬 Publish an Immediate or Delayed Task

Open Swagger UI:

```text
http://localhost:8000/docs
```

Use:

```text
POST /tasks/create
```

## Request Schema

The request body accepts two fields:

- `task_name`: required, 1–200 characters, cannot be blank.
- `delay_seconds`: optional integer between `0` and `MAX_DELAY_SECONDS` (`3600`), defaults to `0`.

### Example 1 — Immediate Task (`delay_seconds = 0`)

```json
{
  "task_name": "generate-report",
  "delay_seconds": 0
}
```

Response (`202 Accepted`):

```json
{
  "task_id": "generated-uuid",
  "task_name": "generate-report",
  "created_at": "2026-10-17T10:00:00+00:00",
  "delay_seconds": 0,
  "queue_name": "tasks.queue",
  "status": "queued"
}
```

### Example 2 — Delayed Task (`delay_seconds = 10`)

```json
{
  "task_name": "generate-report",
  "delay_seconds": 10
}
```

Response (`202 Accepted`):

```json
{
  "task_id": "generated-uuid",
  "task_name": "generate-report",
  "created_at": "2026-10-17T10:00:00+00:00",
  "delay_seconds": 10,
  "queue_name": "tasks.delay.queue",
  "status": "scheduled"
}
```

`202 Accepted` confirms that RabbitMQ accepted the published message into the reported queue (`tasks.queue` or `tasks.delay.queue`). When `delay_seconds=10`, you can watch `tasks.delay.queue` hold `1` ready message in RabbitMQ Management for 10 seconds before it automatically moves to `tasks.queue` and is processed by the `worker`.

## Published Message Structure

Whether a task is immediate or delayed, the serialized JSON message body remains clean and domain-focused:

```json
{
  "task_id": "generated-uuid",
  "task_name": "generate-report",
  "created_at": "2026-10-17T10:00:00+00:00"
}
```

The Producer sets AMQP `BasicProperties`:

```text
content_type=application/json
content_encoding=utf-8
delivery_mode=2
type=task
message_id=<task_id>
timestamp=<unix-timestamp>
expiration=None               (when delay_seconds == 0)
expiration="<milliseconds>"   (when delay_seconds > 0, e.g. "10000")
```

---

# ⏳ RabbitMQ Delay Queue Concepts

## 1. How TTL + Dead-Letter Routing Creates a Delay Queue

RabbitMQ queues are FIFO queues designed to deliver messages to connected consumers immediately. To postpone processing without external plugins:

1. We declare a holding queue (`tasks.delay.queue`) bound to `tasks.delay.exchange` with routing key `tasks.delay`.
2. **No consumer is ever registered on `tasks.delay.queue`.**
3. We configure `tasks.delay.queue` with a Dead Letter Exchange pointing to the **main task exchange (`tasks.exchange`)** and a Dead Letter Routing Key of **`tasks.process`**.
4. When a message in `tasks.delay.queue` reaches the end of its TTL, RabbitMQ treats the expired message as dead-lettered (`reason=expired`) and publishes it to `tasks.exchange` with routing key `tasks.process`.
5. `tasks.exchange` routes the message into `tasks.queue`, where `TaskConsumer` consumes and processes it normally.

## 2. Broker Policies in `rabbitmq/definitions.json`

Production dead-letter and fallback TTL settings are managed via broker policies imported by `rabbitmq_setup`:

```json
{
  "vhosts": [
    {
      "name": "/"
    }
  ],
  "policies": [
    {
      "vhost": "/",
      "name": "tasks-dead-letter-policy",
      "pattern": "^tasks\\.queue$",
      "apply-to": "queues",
      "definition": {
        "dead-letter-exchange": "tasks.dlx",
        "dead-letter-routing-key": "tasks.failed"
      },
      "priority": 10
    },
    {
      "vhost": "/",
      "name": "tasks-delay-policy",
      "pattern": "^tasks\\.delay\\.queue$",
      "apply-to": "queues",
      "definition": {
        "dead-letter-exchange": "tasks.exchange",
        "dead-letter-routing-key": "tasks.process",
        "message-ttl": 3600000
      },
      "priority": 10
    }
  ]
}
```

## 3. Per-Message `expiration` vs. Queue-Level `message-ttl`

RabbitMQ supports TTL at two levels:

- **Per-Message TTL (`BasicProperties.expiration`)**: Specified in milliseconds as a string (e.g., `"10000"` for 10 seconds) on each published message.
- **Queue-Level TTL (`message-ttl` in policy or `x-message-ttl` in queue arguments)**: Specified in milliseconds as an integer (e.g., `3600000` for 1 hour) on the queue.

When **both** are present, RabbitMQ always enforces the **smaller** TTL value. Setting `"message-ttl": 3600000` in `tasks-delay-policy` acts as a safety ceiling so no message accidentally published to `tasks.delay.queue` without an `expiration` property can remain stuck forever.

## 4. Operational Limitation: FIFO Head-of-Line Blocking

A critical RabbitMQ engineering nuance when using per-message `expiration` on a single queue is **Head-of-Line Blocking**:

- RabbitMQ evaluates and expires per-message TTLs **only when a message reaches the head of the queue**.
- Suppose **Task A** (`delay_seconds=60`) is published to `tasks.delay.queue` first, and **Task B** (`delay_seconds=5`) is published to `tasks.delay.queue` one second later.
- Because Task A is sitting at the head of `tasks.delay.queue`, RabbitMQ will **not** dead-letter Task B after 5 seconds. Task B will wait behind Task A until Task A expires at 60 seconds, at which point RabbitMQ immediately expires both Task A and Task B in FIFO order.

### How Production Systems Avoid Head-of-Line Blocking
When a system requires fixed delay tiers (for example, 5s, 30s, 5m), engineers typically declare **separate delay queues per fixed TTL tier** (e.g., `tasks.delay.5s.queue`, `tasks.delay.30s.queue`, `tasks.delay.5m.queue`), where every message in a given queue shares the exact same TTL. We will explore fixed-interval retry delay topologies in **Day 12 — Retry Strategy**.

---

# 📨 ACK, NACK, Reject, and Multi-Hop `x-death` Behavior

Once a message arrives in `tasks.queue` (either immediately or after expiring from `tasks.delay.queue`), `TaskConsumer` applies the same deterministic acknowledgment matrix as P09:

| Processing result in `tasks.queue` | Consumer decision | Broker result |
|---|---|---|
| Success | `basic_ack` | Message removed from `tasks.queue` |
| First transient failure (`redelivered=False`) | `basic_nack(requeue=True)` | Returned directly to `tasks.queue` for one retry |
| Transient failure after redelivery (`redelivered=True`) | `basic_reject(requeue=False)` | Routed via `tasks.dlx` to `tasks.dlq` |
| Permanent failure | `basic_reject(requeue=False)` | Routed via `tasks.dlx` to `tasks.dlq` |
| Invalid JSON message | `basic_reject(requeue=False)` | Routed via `tasks.dlx` to `tasks.dlq` |
| Unexpected failure | `basic_reject(requeue=False)` | Routed via `tasks.dlx` to `tasks.dlq` |

## Multi-Hop `x-death` History

Every time RabbitMQ dead-letters a message, it prepends a new dictionary entry to `properties.headers['x-death']` (most recent event at index `0`).

If a task was originally delayed (`delay_seconds > 0`), expired from `tasks.delay.queue` into `tasks.queue`, and was subsequently rejected from `tasks.queue` into `tasks.dlq`, its `x-death` header in `tasks.dlq` contains **two entries**:

1. `x-death[0]`: `reason="rejected"`, `queue="tasks.queue"`, `exchange="tasks.exchange"`
2. `x-death[1]`: `reason="expired"`, `queue="tasks.delay.queue"`, `exchange="tasks.delay.exchange"`

---

# 🧪 Tests

The P10 test suite is divided into Unit Tests and Integration Tests.

- **Unit Tests** verify application decisions using mocks and fake processors without a running RabbitMQ broker.
- **Integration Tests** connect to a real RabbitMQ broker using isolated UUID topologies (`p10.test.<uuid>.*`).

See [tests/README.md](tests/README.md) for the complete test guide.

## Run Unit Tests

From the P10 project directory:

```bash
pytest tests/unit -v
```

Run an individual Unit Test file:

```bash
pytest tests/unit/test_task_processor.py -v
pytest tests/unit/test_task_handler.py -v
pytest tests/unit/test_topology.py -v
pytest tests/unit/test_producer.py -v
pytest tests/unit/test_task_service.py -v
pytest tests/unit/test_task_consumer.py -v
```

## Run Integration Tests from the Host

Make sure `.env` contains:

```env
RABBITMQ_TEST_HOST=localhost
RABBITMQ_TEST_PORT=5672
```

Start RabbitMQ and import the policies:

```bash
docker compose up -d rabbitmq rabbitmq_setup
```

Run all Integration Tests:

```bash
pytest tests/integration -v
```

Run an individual Integration Test file:

```bash
pytest tests/integration/test_immediate_message_delivery.py -v
pytest tests/integration/test_delayed_message_delivery.py -v
pytest tests/integration/test_queue_ttl_delayed_delivery.py -v
pytest tests/integration/test_head_of_line_blocking.py -v
pytest tests/integration/test_delayed_then_rejected_dead_letter.py -v
```

## Run All Tests

```bash
pytest -v
```

## Run Tests in Docker

Start the required services:

```bash
docker compose up -d rabbitmq rabbitmq_setup fastapi
```

Run Unit Tests in Docker:

```bash
docker compose exec fastapi pytest tests/unit -v
```

Run Integration Tests in Docker (override `RABBITMQ_TEST_HOST` with `rabbitmq`):

Windows PowerShell:

```powershell
docker compose exec `
  -e RABBITMQ_TEST_HOST=rabbitmq `
  fastapi pytest tests/integration -v
```

Run all tests in Docker:

```powershell
docker compose exec `
  -e RABBITMQ_TEST_HOST=rabbitmq `
  fastapi pytest -v
```

Linux or macOS:

```bash
docker compose exec -e RABBITMQ_TEST_HOST=rabbitmq fastapi pytest tests/integration -v
docker compose exec -e RABBITMQ_TEST_HOST=rabbitmq fastapi pytest -v
```

---

# 📋 Integration Scenario Summary

| Scenario File | What It Verifies on a Real RabbitMQ Broker |
|---|---|
| `test_immediate_message_delivery.py` | Immediate publish (`delay_seconds=0`) routes straight to `task_queue` without entering `delay_queue` or adding `x-death`. |
| `test_delayed_message_delivery.py` | Delayed publish (`expiration_ms=400`) stays in `delay_queue` before expiry, then dead-letters into `task_queue` with `x-death[0].reason == 'expired'`. |
| `test_queue_ttl_delayed_delivery.py` | When a delay queue has `x-message-ttl=150` and a message has `expiration_ms=5000`, RabbitMQ enforces the smaller `150ms` TTL and routes to `task_queue`. |
| `test_head_of_line_blocking.py` | A short-TTL message (`100ms`) published behind a long-TTL message (`600ms`) in the same delay queue waits until the `600ms` head message expires, then both arrive in `task_queue` in FIFO order. |
| `test_delayed_then_rejected_dead_letter.py` | A message that expires from `delay_queue` into `task_queue` and is then rejected (`requeue=False`) arrives in `dead_letter_queue` with both `rejected` and `expired` entries in `x-death`. |

---

# 🧩 Component Responsibilities

- **API Layer (`app/api/routes.py`, `app/api/schemas.py`)**: Validates `task_name` and `delay_seconds`, invokes `TaskService`, returns `202 Accepted` with `TaskResponse` (`status='queued'` or `'scheduled'`), and converts `TaskPublishError` to `503 Service Unavailable`.
- **Service Layer (`app/services/task_service.py`)**: Normalizes task data, validates delay bounds, builds the task payload, invokes `Producer.publish(task=..., delay_seconds=...)`, and reports the target queue (`tasks.queue` or `tasks.delay.queue`).
- **Producer Layer (`app/producer/producer.py`)**: Selects immediate (`tasks.exchange`) vs. delayed (`tasks.delay.exchange`) routing, formats `expiration` in milliseconds, declares topology, enables Publisher Confirms (`confirm_delivery`), and publishes persistent messages with `mandatory=True`.
- **Topology Layer (`app/core/topology.py`)**: Declares the dead-letter, main task, and delay exchanges, queues, and bindings in dependency order and validates that all queue and exchange names are distinct.
- **Consumer Layer (`app/consumers/task_consumer.py`)**: Consumes exclusively from `tasks.queue` with `auto_ack=False` and `prefetch_count=1`, delegating processing to `TaskHandler` and executing `basic_ack`, `basic_nack(requeue=True)`, or `basic_reject(requeue=False)`.
- **Handler & Processor Layers (`app/services/task_handler.py`, `app/services/task_processor.py`)**: Execute business validation and processing and classify exceptions into `TransientProcessingError` or `PermanentProcessingError`.

---

# 🔎 Observe the Application

Check service state:

```bash
docker compose ps -a
```

Follow worker logs:

```bash
docker compose logs -f worker
```

Follow API logs:

```bash
docker compose logs -f fastapi
```

Check policy import logs:

```bash
docker compose logs rabbitmq_setup
```

Open RabbitMQ Management (`http://localhost:15672`) and inspect:

- **Exchanges**: `tasks.exchange`, `tasks.delay.exchange`, `tasks.dlx`
- **Queues**: `tasks.queue`, `tasks.delay.queue`, `tasks.dlq`
- **Policies**: `tasks-dead-letter-policy`, `tasks-delay-policy`

---

# 🛑 Stop the Services

Stop and remove containers while preserving the named RabbitMQ data volume:

```bash
docker compose down
```

Stop containers and remove the RabbitMQ data volume:

```bash
docker compose down -v
```

Use `down -v` only when you intentionally want to remove persisted broker data and imported definitions.

---

# 📝 Scope and Limitations

This project focuses on postponing task execution using message/queue TTL and dead-letter routing.

It intentionally does **not** implement:

- Automated multi-attempt retry loops, retry counters via `x-death` inspection, or backoff schedules (covered in **Day 12 — Retry Strategy**).
- Message priority ordering within a queue (covered in **Day 11 — Priority Queue**).
- External broker plugins such as `rabbitmq_delayed_message_exchange` (this project teaches native AMQP TTL + DLX mechanics and their FIFO head-of-line blocking trade-off).
- Exactly-once message processing.

---

# 🔜 Next Step

**Day 11 — Priority Queue**

Learn how to configure RabbitMQ priority queues (`x-max-priority`) and publish prioritized tasks so high-priority messages are delivered ahead of lower-priority messages waiting in the same queue.

---

# 📝 Author

**Mehrad Abbasi**

GitHub:

https://github.com/Mehrad82a

---

# 📄 License

This project is licensed under the MIT License. See the [LICENSE](../../LICENSE) file for details.