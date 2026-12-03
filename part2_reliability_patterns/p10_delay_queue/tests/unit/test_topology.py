"""
Unit tests for RabbitMQTopology.

Component under test:
    RabbitMQTopology

Responsibilities:
    - Declare dead-letter, main task, and delay exchanges, queues, and bindings
      in dependency order.
    - Validate that all queue names and all exchange names are distinct.
    - Reject a closed channel.

RabbitMQ required:
    No. RabbitMQ channel calls are mocked.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, call
import pytest

from app.core.topology import RabbitMQTopology




@pytest.fixture
def topology_config() -> SimpleNamespace:
    return SimpleNamespace(
        task_exchange='tasks.exchange',
        task_queue='tasks.queue',
        task_routing_key='tasks.process',
        delay_exchange='tasks.delay.exchange',
        delay_queue='tasks.delay.queue',
        delay_routing_key='tasks.delay',
        dead_letter_exchange='tasks.dlx',
        dead_letter_queue='tasks.dlq',
        dead_letter_routing_key='tasks.failed',
    )




def test_declare_creates_dead_letter_task_and_delay_topology(
        topology_config: SimpleNamespace,
) -> None:

    channel = MagicMock()
    channel.is_open = True

    topology = RabbitMQTopology(config=topology_config)

    topology.declare(channel)

    assert channel.exchange_declare.call_args_list == [
        call(
            exchange='tasks.dlx',
            exchange_type='direct',
            durable=True,
        ),
        call(
            exchange='tasks.exchange',
            exchange_type='direct',
            durable=True,
        ),
        call(
            exchange='tasks.delay.exchange',
            exchange_type='direct',
            durable=True,
        ),
    ]

    assert channel.queue_declare.call_args_list == [
        call(
            queue='tasks.dlq',
            durable=True,
            exclusive=False,
            auto_delete=False,
        ),
        call(
            queue='tasks.queue',
            durable=True,
            exclusive=False,
            auto_delete=False,
        ),
        call(
            queue='tasks.delay.queue',
            durable=True,
            exclusive=False,
            auto_delete=False,
        ),
    ]

    assert channel.queue_bind.call_args_list == [
        call(
            queue='tasks.dlq',
            exchange='tasks.dlx',
            routing_key='tasks.failed',
        ),
        call(
            queue='tasks.queue',
            exchange='tasks.exchange',
            routing_key='tasks.process',
        ),
        call(
            queue='tasks.delay.queue',
            exchange='tasks.delay.exchange',
            routing_key='tasks.delay',
        ),
    ]



def test_declare_rejects_closed_channel(
        topology_config: SimpleNamespace,
) -> None:

    channel = MagicMock()
    channel.is_open = False

    topology = RabbitMQTopology(config=topology_config)

    with pytest.raises(
        RuntimeError,
        match='open RabbitMQ channel',
    ):
        topology.declare(channel)




@pytest.mark.parametrize(
    ('field_name', 'duplicate_of'),
    [
        ('delay_queue', 'task_queue'),
        ('dead_letter_queue', 'task_queue'),
        ('dead_letter_queue', 'delay_queue'),
    ],
)
def test_constructor_rejects_duplicate_queue_names(
        topology_config: SimpleNamespace,
        field_name: str,
        duplicate_of: str,
) -> None:

    setattr(topology_config, field_name, getattr(topology_config, duplicate_of))

    with pytest.raises(
        ValueError,
        match='queue.*must be different',
    ):
        RabbitMQTopology(config=topology_config)




@pytest.mark.parametrize(
    ('field_name', 'duplicate_of'),
    [
        ('delay_exchange', 'task_exchange'),
        ('dead_letter_exchange', 'task_exchange'),
        ('dead_letter_exchange', 'delay_exchange'),
    ],
)
def test_constructor_rejects_duplicate_exchange_names(
        topology_config: SimpleNamespace,
        field_name: str,
        duplicate_of: str,
) -> None:

    setattr(topology_config, field_name, getattr(topology_config, duplicate_of))

    with pytest.raises(
        ValueError,
        match='exchange.*must be different',
    ):
        RabbitMQTopology(config=topology_config)


