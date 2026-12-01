"""
Unit tests for Producer.

Component under test:
    Producer

Responsibilities:
    - Route immediate tasks (delay_seconds=0) to task_exchange without expiration.
    - Route delayed tasks (delay_seconds>0) to delay_exchange with millisecond
      expiration string.
    - Enable Publisher Confirms and mandatory routing.
    - Validate task_id, delay_seconds, and JSON serialization before connecting.
    - Wrap broker errors into ProducerPublishError and close connection.

RabbitMQ required:
    No. RabbitMQ connection and topology are mocked.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock
import pytest

from app.producer.producer import Producer, ProducerPublishError




@pytest.fixture
def producer_config() -> SimpleNamespace:
    return SimpleNamespace(
        task_exchange='tasks.exchange',
        task_routing_key='tasks.process',
        delay_exchange='tasks.delay.exchange',
        delay_routing_key='tasks.delay',
        max_delay_seconds=3600,
    )



@pytest.fixture
def rabbitmq() -> MagicMock:
    connection = MagicMock()
    connection.connect.return_value = MagicMock()

    return connection



@pytest.fixture
def topology() -> MagicMock:
    return MagicMock()



def test_publish_immediate_task_routes_to_task_exchange_without_expiration(
        task_factory,
        producer_config: SimpleNamespace,
        rabbitmq: MagicMock,
        topology: MagicMock,
) -> None:

    channel = rabbitmq.connect.return_value
    producer = Producer(
        config=producer_config,
        rabbitmq=rabbitmq,
        topology=topology,
    )

    producer.publish(task=task_factory(), delay_seconds=0)

    topology.declare.assert_called_once_with(channel)
    channel.confirm_delivery.assert_called_once()
    channel.basic_publish.assert_called_once()

    publish_kwargs = channel.basic_publish.call_args.kwargs

    assert publish_kwargs['exchange'] == 'tasks.exchange'
    assert publish_kwargs['routing_key'] == 'tasks.process'
    assert publish_kwargs['mandatory'] is True
    assert publish_kwargs['body'] == (
        b'{"task_id":"task-123","task_name":"generate-report",'
        b'"created_at":"2026-10-17T10:00:00+00:00"}'
    )

    properties = publish_kwargs['properties']

    assert properties.content_type == 'application/json'
    assert properties.content_encoding == 'utf-8'
    assert properties.delivery_mode == 2
    assert properties.type == 'task'
    assert properties.message_id == 'task-123'
    assert properties.expiration is None

    rabbitmq.close.assert_called_once()




def test_publish_delayed_task_routes_to_delay_exchange_with_expiration(
        task_factory,
        producer_config: SimpleNamespace,
        rabbitmq: MagicMock,
        topology: MagicMock,
) -> None:

    channel = rabbitmq.connect.return_value
    producer = Producer(
        config=producer_config,
        rabbitmq=rabbitmq,
        topology=topology,
    )

    producer.publish(task=task_factory(), delay_seconds=15)

    topology.declare.assert_called_once_with(channel)
    channel.confirm_delivery.assert_called_once()
    channel.basic_publish.assert_called_once()

    publish_kwargs = channel.basic_publish.call_args.kwargs

    assert publish_kwargs['exchange'] == 'tasks.delay.exchange'
    assert publish_kwargs['routing_key'] == 'tasks.delay'
    assert publish_kwargs['mandatory'] is True

    properties = publish_kwargs['properties']

    assert properties.delivery_mode == 2
    assert properties.message_id == 'task-123'
    assert properties.expiration == '15000'

    rabbitmq.close.assert_called_once()




@pytest.mark.parametrize(
    'invalid_delay',
    [
        -1,
        3601,
        True,
        False,
        '10',
        1.5,
    ],
)
def test_publish_rejects_invalid_delay_seconds(
        task_factory,
        producer_config: SimpleNamespace,
        rabbitmq: MagicMock,
        topology: MagicMock,
        invalid_delay: object,
) -> None:

    producer = Producer(
        config=producer_config,
        rabbitmq=rabbitmq,
        topology=topology,
    )

    with pytest.raises(ValueError):
        producer.publish(
            task=task_factory(),
            delay_seconds=invalid_delay,  # type: ignore[arg-type]
        )

    rabbitmq.connect.assert_not_called()



def test_publish_wraps_broker_failure(
        task_factory,
        producer_config: SimpleNamespace,
        rabbitmq: MagicMock,
        topology: MagicMock,
) -> None:

    rabbitmq.connect.side_effect = OSError('Broker is unavailable')

    producer = Producer(
        config=producer_config,
        rabbitmq=rabbitmq,
        topology=topology,
    )

    with pytest.raises(
        ProducerPublishError,
        match='could not be published',
    ):
        producer.publish(task=task_factory())

    rabbitmq.close.assert_called_once()



def test_publish_rejects_task_without_valid_id(
        producer_config: SimpleNamespace,
        rabbitmq: MagicMock,
        topology: MagicMock,
) -> None:
    producer = Producer(
        config=producer_config,
        rabbitmq=rabbitmq,
        topology=topology,
    )

    with pytest.raises(
        ValueError,
        match='non-empty string task_id',
    ):
        producer.publish(
            task={
                'task_name': 'generate-report',
            }
        )

    rabbitmq.connect.assert_not_called()



def test_publish_rejects_non_serializable_task_value(
        task_factory,
        producer_config: SimpleNamespace,
        rabbitmq: MagicMock,
        topology: MagicMock,
) -> None:
    producer = Producer(
        config=producer_config,
        rabbitmq=rabbitmq,
        topology=topology,
    )

    with pytest.raises(
        ProducerPublishError,
        match='cannot be serialized',
    ):
        producer.publish(
            task=task_factory(extra_value=object()),
        )

    rabbitmq.connect.assert_not_called()




