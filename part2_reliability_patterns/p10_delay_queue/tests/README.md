# P10 Test Suite

This directory contains the Unit Tests and Integration Tests for P10 — Delay Queue.

The test suite verifies:

- Application task validation and normalization.
- Delay bounds validation (`delay_seconds`).
- Failure classification (`TransientProcessingError` vs. `PermanentProcessingError`).
- Producer routing decisions (immediate tasks to `tasks.exchange` vs. delayed tasks to `tasks.delay.exchange` with per-message millisecond `expiration`).
- Service status and target queue reporting (`queued` in `tasks.queue` vs. `scheduled` in `tasks.delay.queue`).
- Consumer ACK, NACK, and Reject decisions on `tasks.queue`.
- RabbitMQ topology declarations for the dead-letter, main task, and delay topologies.
- Immediate task delivery bypassing the delay queue.
- Delayed task holding in `tasks.delay.queue` and automatic dead-letter routing into `tasks.queue` upon TTL expiration (`x-death` reason `expired`).
- Queue-level `x-message-ttl` fallback and minimum-TTL enforcement.
- FIFO Head-of-Line Blocking when a short-TTL message is queued behind a long-TTL message in the same delay queue.
- Multi-hop dead-lettering (`delay.queue` --expired--> `task.queue` --rejected--> `dlq`) preserving both `x-death` entries in reverse chronological order.

Unit Tests use mocks and test fakes and do not require a running RabbitMQ broker.

Integration Tests connect to a real RabbitMQ broker and verify actual broker behavior.

---

# 📁 Directory Structure

```text
tests/
├── README.md
├── __init__.py
├── conftest.py
├── fakes/
│   ├── __init__.py
│   └── task_processors.py
├── helpers/
│   ├── __init__.py
│   └── rabbitmq.py
├── integration/
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_delayed_message_delivery.py
│   ├── test_delayed_then_rejected_dead_letter.py
│   ├── test_head_of_line_blocking.py
│   ├── test_immediate_message_delivery.py
│   └── test_queue_ttl_delayed_delivery.py
└── unit/
    ├── __init__.py
    ├── test_producer.py
    ├── test_task_consumer.py
    ├── test_task_handler.py
    ├── test_task_processor.py
    ├── test_task_service.py
    └── test_topology.py
```

The `__init__.py` files make the test directories importable as Python packages. They are not test modules and are not executed directly.

---

# 🧰 Test Support Files

## `tests/conftest.py`

Provides the shared `task_factory` fixture.

The factory creates a valid task dictionary:

```python
{
    'task_id': 'task-123',
    'task_name': 'generate-report',
    'created_at': '2026-10-17T10:00:00+00:00',
}
```

Tests can override individual values:

```python
task = task_factory(
    task_id='custom-task-id',
    task_name='send-email',
)
```

`conftest.py` is loaded automatically by pytest and is not executed as a standalone test file.

---

## `tests/fakes/task_processors.py`

Contains test-only `TaskProcessor` implementations.

### `SuccessfulTaskProcessor`

Returns a successful processing result. Used to verify the normal `TaskHandler` flow.

### `TemporaryFailingTaskProcessor`

Raises `TimeoutError` to simulate a temporary external dependency failure. `TaskHandler` converts this failure into `TransientProcessingError`.

### `PermanentlyFailingTaskProcessor`

Raises `InvalidTaskError` to simulate an unrecoverable business or validation failure. `TaskHandler` converts this failure into `PermanentProcessingError`.

These fakes belong exclusively in `tests/fakes/` and are never imported by production application code under `app/`.

---

## `tests/helpers/rabbitmq.py`

Provides reusable RabbitMQ utilities for Integration Tests.

### `TestTopology`

A frozen dataclass containing isolated test topology names:

```text
task_exchange
task_queue
task_routing_key
delay_exchange
delay_queue
delay_routing_key
dead_letter_exchange
dead_letter_queue
dead_letter_routing_key
```

### `build_test_topology`

Generates unique topology names using a UUID:

```text
p10.test.<uuid>.exchange
p10.test.<uuid>.queue
p10.test.<uuid>.process
p10.test.<uuid>.delay.exchange
p10.test.<uuid>.delay.queue
p10.test.<uuid>.delay
p10.test.<uuid>.dlx
p10.test.<uuid>.dlq
p10.test.<uuid>.failed
```

Unique names prevent tests from interfering with each other or with the production queues (`tasks.queue`, `tasks.delay.queue`, `tasks.dlq`).

### `RabbitMQTestClient`

Manages:

- RabbitMQ test connections and channels.
- Isolated 3-stage test topology declaration (`delay_queue` --DLX--> `task_exchange` -> `task_queue` --DLX--> `dead_letter_exchange` -> `dead_letter_queue`).
- Custom queue arguments (`task_queue_arguments` and `delay_queue_arguments`).
- Message publishing with optional `expiration_ms`.
- Passive queue ready-message inspection (`message_count`).
- Bounded polling message retrieval (`wait_for_message` with `auto_ack=False`).
- Topology cleanup (`delete_topology`).
- `x-death` header extraction (`get_x_death` and `get_x_death_entries`).

Production topology uses RabbitMQ policies imported from `rabbitmq/definitions.json`. Integration Tests use explicit queue arguments on unique UUID queues so every test runs in complete isolation.

---

## `tests/integration/conftest.py`

Defines Integration Test fixtures.

### `rabbitmq_client`

For every test, this fixture:

1. Creates `RabbitMQTestClient`.
2. Connects to RabbitMQ.
3. Provides the connected client to the test.
4. Closes the connection during cleanup.

If RabbitMQ cannot be reached, the fixture fails the test with a clear connection message.

### `topology`

For every test using this fixture:

1. Generates unique exchange and queue names via `build_test_topology()`.
2. Declares the dead-letter, main task, and delay test topologies.
3. Yields the `TestTopology` to the test.
4. Deletes all three queues and three exchanges afterward.

---

# 🧪 Unit Tests

Unit Tests verify application decisions in isolation without connecting to RabbitMQ.

Run all Unit Tests:

```bash
pytest tests/unit -v
```

---

## `test_task_processor.py`

Tests `DefaultTaskProcessor`:

- Processes a valid task successfully.
- Trims surrounding whitespace from `task_id` and `task_name`.
- Rejects missing, empty, blank, or non-string `task_id` and `task_name` with `InvalidTaskError`.
- Rejects a negative processing duration with `ValueError`.

Run:

```bash
pytest tests/unit/test_task_processor.py -v
```

---

## `test_task_handler.py`

Tests `TaskHandler`:

- Returns the result from a successful processor.
- Converts `TimeoutError` into `TransientProcessingError`.
- Converts `InvalidTaskError` into `PermanentProcessingError`.
- Rejects a blank handler name.

Run:

```bash
pytest tests/unit/test_task_handler.py -v
```

---

## `test_topology.py`

Tests `RabbitMQTopology` with a mocked channel:

- Declares `tasks.dlx`, `tasks.exchange`, and `tasks.delay.exchange` in dependency order.
- Declares `tasks.dlq`, `tasks.queue`, and `tasks.delay.queue` as durable queues without hardcoded DLX arguments.
- Binds all three queues to their exchanges using their configured routing keys.
- Rejects a closed channel with `RuntimeError`.
- Rejects any duplicate queue names among `task_queue`, `delay_queue`, and `dead_letter_queue`.
- Rejects any duplicate exchange names among `task_exchange`, `delay_exchange`, and `dead_letter_exchange`.

Run:

```bash
pytest tests/unit/test_topology.py -v
```

---

## `test_producer.py`

Tests `Producer` with mocked RabbitMQ connection and topology:

- Publishes immediate tasks (`delay_seconds=0`) to `tasks.exchange` (`routing_key='tasks.process'`) with `properties.expiration is None`.
- Publishes delayed tasks (`delay_seconds=15`) to `tasks.delay.exchange` (`routing_key='tasks.delay'`) with `properties.expiration == '15000'`.
- Declares topology and enables Publisher Confirms (`confirm_delivery`) before publishing.
- Publishes persistent messages (`delivery_mode=2`) with `mandatory=True`.
- Rejects invalid `delay_seconds` (negative, above `max_delay_seconds`, boolean, or non-integer) before opening a RabbitMQ connection.
- Rejects a missing or blank `task_id` before opening a connection.
- Rejects non-serializable payloads with `ProducerPublishError`.
- Wraps broker errors in `ProducerPublishError` and always closes the connection.

Run:

```bash
pytest tests/unit/test_producer.py -v
```

---

## `test_task_service.py`

Tests `TaskService` with a mocked `Producer`:

- Immediate tasks (`delay_seconds=0`): generates UUID `task_id` and UTC `created_at`, calls `Producer.publish(..., delay_seconds=0)`, and returns `delay_seconds=0`, `queue_name='tasks.queue'`, and `status='queued'`.
- Delayed tasks (`delay_seconds=30`): calls `Producer.publish(..., delay_seconds=30)` and returns `delay_seconds=30`, `queue_name='tasks.delay.queue'`, and `status='scheduled'`.
- Rejects invalid `delay_seconds` and blank `task_name` values without calling the Producer.
- Wraps `ProducerPublishError` into `TaskPublishError`.

Run:

```bash
pytest tests/unit/test_task_service.py -v
```

---

## `test_task_consumer.py`

Tests `TaskConsumer` with mocked Handler, RabbitMQ connection, topology, and channel:

- Registers `basic_consume` exclusively on `tasks.queue` with `auto_ack=False` and `prefetch_count=1`.
- Sends `basic_ack` after successful processing.
- Sends `basic_nack(requeue=True)` on the first transient failure (`redelivered=False`).
- Sends `basic_reject(requeue=False)` on a transient failure after redelivery (`redelivered=True`).
- Sends `basic_reject(requeue=False)` on a permanent failure, malformed JSON payload, or unexpected exception.
- Stops an active channel cleanly when `stop()` is called.

Run:

```bash
pytest tests/unit/test_task_consumer.py -v
```

---

# 🔌 Integration Tests

Integration Tests require a running RabbitMQ broker and verify real broker behavior.

Configure host-side test settings in `.env`:

```env
RABBITMQ_TEST_HOST=localhost
RABBITMQ_TEST_PORT=5672
RABBITMQ_USER=your_rabbitmq_username
RABBITMQ_PASS=your_rabbitmq_password
RABBITMQ_VIRTUAL_HOST=/
```

Start RabbitMQ:

```bash
docker compose up -d rabbitmq rabbitmq_setup
```

Run all Integration Tests:

```bash
pytest tests/integration -v
```

---

## `test_immediate_message_delivery.py`

Scenario: Immediate task delivery (`delay_seconds=0`).

Flow:

```text
Publish message to task_exchange
    ↓
Retrieve immediately from task_queue
    ↓
Verify no x-death header exists
    ↓
Send basic_ack
    ↓
Verify delay_queue and dead_letter_queue are empty
```

Run:

```bash
pytest tests/integration/test_immediate_message_delivery.py -v
```

---

## `test_delayed_message_delivery.py`

Scenario: Per-message TTL delayed task delivery.

Flow:

```text
Publish message to delay_exchange with expiration_ms=400
    ↓
Verify task_queue is empty before TTL elapses and delay_queue has 1 message
    ↓
Wait for 400ms TTL to expire
    ↓
RabbitMQ dead-letters message from delay_queue to task_exchange -> task_queue
    ↓
Retrieve message from task_queue
    ↓
Verify x-death reason='expired' and queue=delay_queue
    ↓
Send basic_ack
```

Run:

```bash
pytest tests/integration/test_delayed_message_delivery.py -v
```

---

## `test_queue_ttl_delayed_delivery.py`

Scenario: Queue-level `x-message-ttl` fallback and minimum-TTL enforcement.

Flow:

```text
Declare delay_queue with x-message-ttl=150
    ↓
Publish message with per-message expiration_ms=5000
    ↓
RabbitMQ enforces the smaller TTL (150ms)
    ↓
Message expires and routes to task_queue with x-death reason='expired'
    ↓
Send basic_ack
```

Run:

```bash
pytest tests/integration/test_queue_ttl_delayed_delivery.py -v
```

---

## `test_head_of_line_blocking.py`

Scenario: FIFO Head-of-Line Blocking with per-message TTLs on a single delay queue.

Flow:

```text
Publish slow_task (expiration_ms=600) to delay_exchange
    ↓
Publish fast_task (expiration_ms=100) behind slow_task in the same delay_queue
    ↓
Wait 250ms (fast_task's 100ms TTL has passed, slow_task's 600ms TTL has not)
    ↓
Verify task_queue is still empty (fast_task is blocked behind slow_task)
    ↓
Wait for slow_task to expire (~600ms)
    ↓
Verify both messages arrive in task_queue in FIFO order (slow_task first, fast_task second)
    ↓
Send basic_ack for both deliveries
```

Run:

```bash
pytest tests/integration/test_head_of_line_blocking.py -v
```

---

## `test_delayed_then_rejected_dead_letter.py`

Scenario: Multi-hop dead-lettering (`delay_queue` -> `task_queue` -> `dead_letter_queue`).

Flow:

```text
Publish message to delay_exchange with expiration_ms=150
    ↓
Message expires in delay_queue and routes to task_queue (x-death[0].reason='expired')
    ↓
Retrieve from task_queue and call basic_reject(requeue=False)
    ↓
RabbitMQ routes rejected message to dead_letter_queue
    ↓
Retrieve from dead_letter_queue and verify 2 x-death entries:
  - x-death[0]: reason='rejected', queue=task_queue
  - x-death[1]: reason='expired', queue=delay_queue
    ↓
Send basic_ack
```

Run:

```bash
pytest tests/integration/test_delayed_then_rejected_dead_letter.py -v
```

---

# ▶️ Running the Test Suite

Execute commands from:

```text
part2_reliability_patterns/p10_delay_queue
```

## Run All Unit Tests

```bash
pytest tests/unit -v
```

## Run All Integration Tests

```bash
pytest tests/integration -v
```

## Run All Tests

```bash
pytest -v
```

---

# 🐳 Running Tests with Docker

Start RabbitMQ and the FastAPI container:

```bash
docker compose up -d rabbitmq rabbitmq_setup fastapi
```

## Run Unit Tests in Docker

```bash
docker compose exec fastapi pytest tests/unit -v
```

## Run Integration Tests in Docker

When running inside Docker, override `RABBITMQ_TEST_HOST` with the Compose service name `rabbitmq`:

Windows PowerShell:

```powershell
docker compose exec `
  -e RABBITMQ_TEST_HOST=rabbitmq `
  fastapi pytest tests/integration -v
```

Linux or macOS:

```bash
docker compose exec -e RABBITMQ_TEST_HOST=rabbitmq fastapi pytest tests/integration -v
```

## Run All Tests in Docker

Windows PowerShell:

```powershell
docker compose exec `
  -e RABBITMQ_TEST_HOST=rabbitmq `
  fastapi pytest -v
```

Linux or macOS:

```bash
docker compose exec -e RABBITMQ_TEST_HOST=rabbitmq fastapi pytest -v
```

---

# 📊 Interpreting Test Results

- `PASSED`: The expected application decision or RabbitMQ broker behavior was observed.
- `FAILED`: An assertion did not match the observed result. Check queue routing, TTL values, `x-death` headers, or mock call arguments.
- `ERROR`: Test setup or fixture creation failed before reaching the test assertions (for example, RabbitMQ is not running or credentials in `.env` do not match the broker).

---

# 🧹 Test Isolation and Cleanup

Every Integration Test generates a unique UUID prefix (`p10.test.<uuid>.*`) for its exchanges, queues, and routing keys.

After each test completes (even if an assertion fails), `delete_topology` deletes:

- `delay_queue`
- `task_queue`
- `dead_letter_queue`
- `delay_exchange`
- `task_exchange`
- `dead_letter_exchange`

and closes the test connection so the production `tasks.queue`, `tasks.delay.queue`, and `tasks.dlq` are never modified.