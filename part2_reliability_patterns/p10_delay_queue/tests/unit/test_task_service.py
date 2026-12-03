"""
Unit tests for TaskService.

Component under test:
    TaskService

Responsibilities:
    - Build task payloads with UUID task_id and UTC created_at.
    - Validate task_name and delay_seconds.
    - Pass delay_seconds to Producer.publish.
    - Return queue_name='tasks.queue' and status='queued' for immediate tasks.
    - Return queue_name='tasks.delay.queue' and status='scheduled' for delayed tasks.
    - Convert ProducerPublishError into TaskPublishError.

RabbitMQ required:
    No. Producer is mocked.
"""


from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID
import pytest

from app.producer.producer import ProducerPublishError
from app.services.exceptions import TaskPublishError
from app.services.task_service import TaskService




@pytest.fixture
def service_config() -> SimpleNamespace:
    return SimpleNamespace(
        task_queue='tasks.queue',
        delay_queue='tasks.delay.queue',
        max_delay_seconds=3600,
    )




def test_send_task_builds_and_publishes_immediate_task(
        service_config: SimpleNamespace,
) -> None:
    producer = MagicMock()
    service = TaskService(
        producer=producer,
        config=service_config,
    )

    result = service.send_task(task_name='  generate-report  ')

    producer.publish.assert_called_once()

    publish_kwargs = producer.publish.call_args.kwargs
    published_task = publish_kwargs['task']

    assert publish_kwargs['delay_seconds'] == 0
    assert UUID(published_task['task_id'])
    assert published_task['task_name'] == 'generate-report'
    assert datetime.fromisoformat(published_task['created_at'])

    assert result['task_id'] == published_task['task_id']
    assert result['task_name'] == 'generate-report'
    assert result['delay_seconds'] == 0
    assert result['queue_name'] == 'tasks.queue'
    assert result['status'] == 'queued'




def test_send_task_schedules_delayed_task(
        service_config: SimpleNamespace,
) -> None:
    producer = MagicMock()
    service = TaskService(
        producer=producer,
        config=service_config,
    )

    result = service.send_task(
        task_name='generate-report',
        delay_seconds=30,
    )

    producer.publish.assert_called_once()

    publish_kwargs = producer.publish.call_args.kwargs
    published_task = publish_kwargs['task']

    assert publish_kwargs['delay_seconds'] == 30
    assert result['task_id'] == published_task['task_id']
    assert result['delay_seconds'] == 30
    assert result['queue_name'] == 'tasks.delay.queue'
    assert result['status'] == 'scheduled'




@pytest.mark.parametrize(
    'invalid_delay',
    [
        -1,
        3601,
        True,
        '15',
    ],
)
def test_send_task_rejects_invalid_delay_seconds(
        service_config: SimpleNamespace,
        invalid_delay: object,
) -> None:
    producer = MagicMock()
    service = TaskService(
        producer=producer,
        config=service_config,
    )

    with pytest.raises(ValueError):
        service.send_task(
            task_name='generate-report',
            delay_seconds=invalid_delay,  # type: ignore[arg-type]
        )

    producer.publish.assert_not_called()



def test_send_task_wraps_producer_failure(
        service_config: SimpleNamespace,
) -> None:
    producer = MagicMock()
    producer.publish.side_effect = ProducerPublishError('Broker failure')

    service = TaskService(
        producer=producer,
        config=service_config,
    )

    with pytest.raises(
        TaskPublishError,
        match='could not be published',
    ):
        service.send_task(task_name='generate-report')



def test_send_task_rejects_blank_task_name(
        service_config: SimpleNamespace,
) -> None:
    producer = MagicMock()

    service = TaskService(
        producer=producer,
        config=service_config,
    )

    with pytest.raises(
        ValueError,
        match='Task name cannot be empty',
    ):
        service.send_task(task_name='   ')

    producer.publish.assert_not_called()


