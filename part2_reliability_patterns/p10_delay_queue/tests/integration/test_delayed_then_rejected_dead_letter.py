"""
Scenario: delayed task expires into main task queue and is then rejected to DLQ.

RabbitMQ behavior tested:
    When a message first expires in the delay queue (dead-lettered to the main
    task queue) and is subsequently rejected without requeue from the main task
    queue (dead-lettered to the failure DLQ), RabbitMQ preserves both events in
    the x-death header list in reverse chronological order:
        1. reason='rejected' from task_queue
        2. reason='expired' from delay_queue

RabbitMQ required:
    Yes. This integration test connects to a real RabbitMQ broker.
"""


import json
from tests.helpers.rabbitmq import RabbitMQTestClient, TestTopology



def test_delayed_task_rejected_from_task_queue_reaches_dlq_with_full_x_death_history(
        rabbitmq_client: RabbitMQTestClient,
        topology: TestTopology,
) -> None:

    task = {
        'task_id': 'delayed-then-rejected-123',
        'task_name': 'generate-report',
    }

    rabbitmq_client.publish(
        exchange=topology.delay_exchange,
        routing_key=topology.delay_routing_key,
        body=json.dumps(task).encode('utf-8'),
        expiration_ms=150,
    )

    # 1. Wait for the task to expire from delay_queue into task_queue.
    task_delivery = rabbitmq_client.wait_for_message(
        topology.task_queue,
        timeout=5.0,
    )
    assert task_delivery is not None

    task_method, task_properties, task_body = task_delivery
    assert json.loads(task_body) == task

    first_death = rabbitmq_client.get_x_death(task_properties)
    assert first_death['reason'] == 'expired'
    assert first_death['queue'] == topology.delay_queue

    # 2. Reject the delivery from task_queue without requeueing.
    rabbitmq_client.channel.basic_reject(
        delivery_tag=task_method.delivery_tag,
        requeue=False,
    )

    # 3. Verify the message arrives in dead_letter_queue with both x-death entries.
    dlq_delivery = rabbitmq_client.wait_for_message(
        topology.dead_letter_queue,
        timeout=5.0,
    )
    assert dlq_delivery is not None

    dlq_method, dlq_properties, dlq_body = dlq_delivery
    assert json.loads(dlq_body) == task

    x_death_entries = rabbitmq_client.get_x_death_entries(dlq_properties)

    assert len(x_death_entries) == 2

    assert x_death_entries[0]['reason'] == 'rejected'
    assert x_death_entries[0]['queue'] == topology.task_queue

    assert x_death_entries[1]['reason'] == 'expired'
    assert x_death_entries[1]['queue'] == topology.delay_queue

    rabbitmq_client.channel.basic_ack(delivery_tag=dlq_method.delivery_tag)


