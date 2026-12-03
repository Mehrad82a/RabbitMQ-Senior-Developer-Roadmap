"""
Scenario: FIFO head-of-line blocking with per-message TTLs on a single delay queue.

RabbitMQ behavior tested:
    RabbitMQ expires per-message TTLs only when a message reaches the head of
    a queue. If a message with a long TTL (600ms) is published ahead of a
    message with a short TTL (100ms) in the same delay queue, the short-TTL
    message is blocked behind the head message until the head message expires.
    Once the head message expires, both messages are dead-lettered to the main
    task queue in FIFO order.

RabbitMQ required:
    Yes. This integration test connects to a real RabbitMQ broker.
"""


import json
from tests.helpers.rabbitmq import RabbitMQTestClient, TestTopology



def test_short_ttl_message_waits_behind_long_ttl_message_at_queue_head(
        rabbitmq_client: RabbitMQTestClient,
        topology: TestTopology,
) -> None:

    slow_task = {
        'task_id': 'slow-head-task-1',
        'task_name': 'slow-delayed-task',
    }
    fast_task = {
        'task_id': 'fast-second-task-2',
        'task_name': 'fast-delayed-task',
    }

    # 1. Publish slow_task at the head of the delay queue (600ms TTL).
    rabbitmq_client.publish(
        exchange=topology.delay_exchange,
        routing_key=topology.delay_routing_key,
        body=json.dumps(slow_task).encode('utf-8'),
        expiration_ms=600,
    )

    # 2. Publish fast_task behind slow_task (100ms TTL).
    rabbitmq_client.publish(
        exchange=topology.delay_exchange,
        routing_key=topology.delay_routing_key,
        body=json.dumps(fast_task).encode('utf-8'),
        expiration_ms=100,
    )

    # 3. Wait 250ms: fast_task's 100ms TTL has elapsed, but slow_task is still
    #    at the head of the delay queue, so task_queue receives nothing yet.
    blocked_check = rabbitmq_client.wait_for_message(
        topology.task_queue,
        timeout=0.25,
    )
    assert blocked_check is None

    # 4. Once slow_task expires (~600ms), both messages arrive in FIFO order.
    first_delivery = rabbitmq_client.wait_for_message(
        topology.task_queue,
        timeout=5.0,
    )
    assert first_delivery is not None
    first_method, _, first_body = first_delivery
    assert json.loads(first_body) == slow_task
    rabbitmq_client.channel.basic_ack(delivery_tag=first_method.delivery_tag)

    second_delivery = rabbitmq_client.wait_for_message(
        topology.task_queue,
        timeout=5.0,
    )
    assert second_delivery is not None
    second_method, _, second_body = second_delivery
    assert json.loads(second_body) == fast_task
    rabbitmq_client.channel.basic_ack(delivery_tag=second_method.delivery_tag)


