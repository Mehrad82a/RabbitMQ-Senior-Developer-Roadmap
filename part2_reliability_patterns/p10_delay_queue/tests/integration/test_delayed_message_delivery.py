"""
Scenario: per-message TTL delayed task delivery.

RabbitMQ behavior tested:
    A message published to the delay exchange with a per-message millisecond
    expiration property remains in the consumer-less delay queue before the
    TTL elapses, and is then automatically dead-lettered into the main task
    queue with x-death reason 'expired'.

RabbitMQ required:
    Yes. This integration test connects to a real RabbitMQ broker.
"""


import json
from tests.helpers.rabbitmq import RabbitMQTestClient, TestTopology



def test_delayed_message_waits_in_delay_queue_then_routes_to_task_queue(
        rabbitmq_client: RabbitMQTestClient,
        topology: TestTopology,
) -> None:

    task = {
        'task_id': 'delayed-task-123',
        'task_name': 'generate-report',
    }

    rabbitmq_client.publish(
        exchange=topology.delay_exchange,
        routing_key=topology.delay_routing_key,
        body=json.dumps(task).encode('utf-8'),
        expiration_ms=400,
    )

    # Before the 400ms TTL expires, the main task queue must still be empty.
    early_delivery = rabbitmq_client.wait_for_message(
        topology.task_queue,
        timeout=0.1,
    )
    assert early_delivery is None
    assert rabbitmq_client.message_count(topology.delay_queue) == 1

    # After the TTL expires, RabbitMQ routes the message to the main task queue.
    delivery = rabbitmq_client.wait_for_message(
        topology.task_queue,
        timeout=5.0,
    )

    assert delivery is not None

    method, properties, body = delivery

    assert json.loads(body) == task

    x_death = rabbitmq_client.get_x_death(properties)

    assert x_death['reason'] == 'expired'
    assert x_death['queue'] == topology.delay_queue

    rabbitmq_client.channel.basic_ack(delivery_tag=method.delivery_tag)

    assert rabbitmq_client.message_count(topology.delay_queue) == 0
    assert rabbitmq_client.message_count(topology.dead_letter_queue) == 0




