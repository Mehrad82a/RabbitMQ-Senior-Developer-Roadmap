"""
Scenario: immediate task delivery (delay_seconds = 0).

RabbitMQ behavior tested:
    Publishing a message directly to the main task exchange routes it
    immediately to the main task queue without entering the delay queue
    or adding dead-letter x-death metadata.

RabbitMQ required:
    Yes. This integration test connects to a real RabbitMQ broker.
"""


import json
from tests.helpers.rabbitmq import RabbitMQTestClient, TestTopology



def test_immediate_message_bypasses_delay_queue_and_arrives_in_task_queue(
        rabbitmq_client: RabbitMQTestClient,
        topology: TestTopology,
) -> None:

    task = {
        'task_id': 'immediate-task-123',
        'task_name': 'generate-report',
    }

    rabbitmq_client.publish(
        exchange=topology.task_exchange,
        routing_key=topology.task_routing_key,
        body=json.dumps(task).encode('utf-8'),
    )

    delivery = rabbitmq_client.wait_for_message(
        topology.task_queue,
        timeout=2.0,
    )

    assert delivery is not None

    method, properties, body = delivery

    assert json.loads(body) == task
    assert not (properties.headers or {}).get('x-death')

    rabbitmq_client.channel.basic_ack(delivery_tag=method.delivery_tag)

    assert rabbitmq_client.message_count(topology.delay_queue) == 0
    assert rabbitmq_client.message_count(topology.dead_letter_queue) == 0



