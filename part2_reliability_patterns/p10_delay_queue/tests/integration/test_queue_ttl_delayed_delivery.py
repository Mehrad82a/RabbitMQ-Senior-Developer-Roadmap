"""
Scenario: queue-level message TTL fallback and minimum-TTL enforcement.

RabbitMQ behavior tested:
    When a delay queue is configured with x-message-ttl and a message is
    published either without a per-message expiration or with a larger
    per-message expiration, RabbitMQ enforces the smaller queue-level TTL
    and dead-letters the message to the main task queue upon expiration.

RabbitMQ required:
    Yes. This integration test connects to a real RabbitMQ broker.
"""


import json
from tests.helpers.rabbitmq import (
    RabbitMQTestClient,
    build_test_topology,
)



def test_queue_level_ttl_expires_message_when_smaller_than_message_expiration(
        rabbitmq_client: RabbitMQTestClient,
) -> None:

    topology = build_test_topology()

    rabbitmq_client.declare_topology(
        topology,
        delay_queue_arguments={
            'x-message-ttl': 150,
        },
    )

    try:
        task = {
            'task_id': 'queue-ttl-task-123',
            'task_name': 'generate-report',
        }

        # Publish with a 5000ms per-message expiration; the 150ms queue TTL wins.
        rabbitmq_client.publish(
            exchange=topology.delay_exchange,
            routing_key=topology.delay_routing_key,
            body=json.dumps(task).encode('utf-8'),
            expiration_ms=5000,
        )

        delivery = rabbitmq_client.wait_for_message(
            topology.task_queue,
            timeout=2.0,
        )

        assert delivery is not None

        method, properties, body = delivery

        assert json.loads(body) == task

        x_death = rabbitmq_client.get_x_death(properties)

        assert x_death['reason'] == 'expired'
        assert x_death['queue'] == topology.delay_queue

        rabbitmq_client.channel.basic_ack(delivery_tag=method.delivery_tag)

    finally:
        rabbitmq_client.delete_topology(topology)



