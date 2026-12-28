"""The broker connection: heartbeat, and a goodbye on a clean shutdown."""

import asyncio
import json

from app.hub import Hub
from app.state import TrafficState
from app.ws import WSManager
from mqtt import consumer


class FakeClient:
    def __init__(self, *_args, will=None, **_kwargs):
        self.will, self.published, self.topics = will, [], []
        FakeClient.last = self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_exc):
        self.closed_after = len(self.published)

    async def subscribe(self, topic, qos):
        self.topics.append(topic)

    async def publish(self, topic, payload, qos, retain):
        self.published.append((topic, json.loads(payload)["payload"]["status"], retain))

    @property
    async def messages(self):
        await asyncio.Event().wait()
        yield


def test_shutdown_is_announced_before_disconnecting(monkeypatch):
    monkeypatch.setattr(consumer.aiomqtt, "Client", FakeClient)
    hub, publisher = Hub(TrafficState(), WSManager(), v2i_keys={}), consumer.MqttPublisher()

    async def run():
        task = asyncio.create_task(consumer.run_consumer(hub, publisher))
        await asyncio.sleep(0.05)
        assert hub.state.mqtt_connected
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
    client = FakeClient.last
    assert json.loads(client.will.payload)["payload"]["status"] == "offline"
    assert [(s, r) for _, s, r in client.published] == [("online", True), ("offline", True)]
    assert client.closed_after == 2  # both went out while still connected
    assert not hub.state.mqtt_connected and publisher.client is None
