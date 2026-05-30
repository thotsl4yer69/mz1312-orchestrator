"""MQTT tool — publish/subscribe for fleet messaging.

Used to push commands to Drifter nodes and receive telemetry.
"""
from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from typing import Any

try:
    import paho.mqtt.client as mqtt  # type: ignore
    _HAS_PAHO = True
except ImportError:  # pragma: no cover - optional dep
    _HAS_PAHO = False


@dataclass
class MqttTool:
    name: str = "mqtt"
    description: str = "Publish a JSON payload to an MQTT topic; optionally wait for a reply."

    async def publish(
        self,
        topic: str,
        payload: dict[str, Any],
        *,
        host: str = "localhost",
        port: int = 1883,
        qos: int = 1,
        retain: bool = False,
        timeout: float = 5.0,
        ctx: Any = None,
    ) -> dict[str, Any]:
        if not _HAS_PAHO:
            return {"ok": False, "error": "paho-mqtt not installed"}

        def _publish():
            client = mqtt.Client()
            client.connect(host, port, keepalive=int(timeout))
            client.loop_start()
            info = client.publish(topic, json.dumps(payload), qos=qos, retain=retain)
            info.wait_for_publish(timeout=timeout)
            client.loop_stop()
            client.disconnect()
            return info.is_published()

        loop = asyncio.get_event_loop()
        ok = await loop.run_in_executor(None, _publish)
        if ctx is not None:
            ctx.record("mqtt.pub", {"topic": topic, "ok": ok})
        return {"ok": bool(ok), "topic": topic}

    async def request(
        self,
        topic: str,
        payload: dict[str, Any],
        reply_topic: str,
        *,
        host: str = "localhost",
        port: int = 1883,
        timeout: float = 10.0,
        ctx: Any = None,
    ) -> dict[str, Any]:
        if not _HAS_PAHO:
            return {"ok": False, "error": "paho-mqtt not installed"}

        loop = asyncio.get_event_loop()
        future: asyncio.Future[dict[str, Any]] = loop.create_future()

        def _on_message(_client, _userdata, message):  # type: ignore
            try:
                data = json.loads(message.payload.decode("utf-8"))
            except Exception as exc:
                data = {"raw": message.payload.decode("utf-8", errors="replace"), "error": str(exc)}
            if not future.done():
                loop.call_soon_threadsafe(future.set_result, data)

        def _run():
            client = mqtt.Client()
            client.on_message = _on_message
            client.connect(host, port)
            client.subscribe(reply_topic, qos=1)
            client.loop_start()
            client.publish(topic, json.dumps(payload), qos=1)
            return client

        client = await loop.run_in_executor(None, _run)
        try:
            data = await asyncio.wait_for(future, timeout=timeout)
            result = {"ok": True, "reply": data}
        except asyncio.TimeoutError:
            result = {"ok": False, "error": "timeout"}
        finally:
            client.loop_stop()
            client.disconnect()
        if ctx is not None:
            ctx.record("mqtt.req", {"topic": topic, "ok": result["ok"]})
        return result

    async def run(self, action: str = "publish", **kw: Any) -> dict[str, Any]:
        if action == "publish":
            return await self.publish(**kw)
        if action == "request":
            return await self.request(**kw)
        return {"ok": False, "error": f"unknown mqtt action: {action}"}


TOOL = MqttTool()
