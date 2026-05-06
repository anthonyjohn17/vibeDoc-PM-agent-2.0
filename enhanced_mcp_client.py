#!/usr/bin/env python3
"""
Async-friendly MCP-over-SHTTP client tuned for hosted ModelScope SSE gateways.

Supports HTTP 202 flows where results arrive on the same SSE stream.
"""

import requests
import json
import time
import threading
import queue
import logging
from typing import Dict, Any, Optional, Tuple
from dataclasses import dataclass
from urllib.parse import urljoin

logger = logging.getLogger(__name__)


@dataclass
class AsyncMCPResult:
    """Outcome of one async MCP call."""
    success: bool
    data: str
    service_name: str
    execution_time: float
    session_id: Optional[str] = None
    error_message: Optional[str] = None


class AsyncMCPClient:
    """Minimal async helper around JSON-RPC tools/call + SSE polling."""

    def __init__(self):
        self.timeout = 60
        self.result_timeout = 30

        self.mcp_services = {
            "fetch": {
                "url": "https://mcp.api-inference.modelscope.net/6ec508e067dc41/sse",
                "name": "Fetch MCP",
                "enabled": True,
                "tools": {
                    "fetch": {
                        "url": "string",
                        "max_length": "integer",
                        "start_index": "integer",
                        "raw": "boolean",
                    }
                },
            },
            "deepwiki": {
                "url": "https://mcp.api-inference.modelscope.net/d4ed08072d2846/sse",
                "name": "DeepWiki MCP",
                "enabled": True,
                "tools": {
                    "deepwiki_fetch": {
                        "url": "string",
                        "mode": "string",
                        "maxDepth": "integer",
                    }
                },
            },
        }

    def _get_sse_endpoint(
        self, service_url: str
    ) -> Tuple[bool, Optional[str], Optional[str]]:
        try:
            headers = {
                "Accept": "text/event-stream",
                "Cache-Control": "no-cache",
            }

            logger.info(f"🔗 Opening SSE: {service_url}")
            response = requests.get(service_url, headers=headers, timeout=15, stream=True)

            if response.status_code != 200:
                logger.error(f"❌ SSE handshake failed: HTTP {response.status_code}")
                return False, None, None

            for line in response.iter_lines(decode_unicode=True):
                if line.startswith("data: "):
                    data = line[6:]
                    if "/messages/" in data and "session_id=" in data:
                        session_id = data.split("session_id=")[1]
                        logger.info(f"✅ session_id acquired")
                        response.close()
                        return True, data, session_id
                elif line == "":
                    break

            response.close()
            logger.error("❌ Could not derive JSON-RPC endpoint from SSE preamble")
            return False, None, None

        except Exception as e:
            logger.error(f"💥 SSE handshake error: {str(e)}")
            return False, None, None

    def _listen_for_result(self, service_url: str, session_id: str, result_queue: queue.Queue):
        try:
            headers = {
                "Accept": "text/event-stream",
                "Cache-Control": "no-cache",
            }

            logger.info("👂 Listening for async MCP payload…")
            response = requests.get(
                service_url, headers=headers, timeout=self.result_timeout, stream=True
            )

            if response.status_code != 200:
                result_queue.put(("error", f"Listen stream failed: HTTP {response.status_code}"))
                return

            for line in response.iter_lines(decode_unicode=True):
                if line.startswith("data: "):
                    data_str = line[6:]
                    try:
                        data = json.loads(data_str)
                        if isinstance(data, dict):
                            if "result" in data or "error" in data:
                                logger.info("✅ MCP payload received")
                                result_queue.put(("success", data))
                                break
                            if "id" in data:
                                result_queue.put(("success", data))
                                break
                    except json.JSONDecodeError:
                        if len(data_str.strip()) > 10:
                            logger.info("✅ Plain-text payload received")
                            result_queue.put(("success", {"result": {"text": data_str}}))
                            break
                elif line.startswith("event: "):
                    event_type = line[7:]
                    logger.debug(f"📨 SSE event: {event_type}")

            response.close()

        except requests.exceptions.Timeout:
            logger.warning("⏰ Listen stream timed out")
            result_queue.put(("timeout", "Timed out waiting for MCP result"))
        except Exception as e:
            logger.error(f"💥 Listener error: {str(e)}")
            result_queue.put(("error", f"Listener error: {str(e)}"))

    def call_mcp_service_async(
        self,
        service_key: str,
        tool_name: str,
        tool_args: Dict[str, Any],
    ) -> AsyncMCPResult:
        if service_key not in self.mcp_services:
            return AsyncMCPResult(
                success=False,
                data="",
                service_name=service_key,
                execution_time=0.0,
                error_message=f"Unknown MCP profile: {service_key}",
            )

        service_config = self.mcp_services[service_key]
        service_url = service_config["url"]
        service_name = service_config["name"]

        start_time = time.time()

        logger.info(f"🚀 Invoking {service_name}")
        logger.info(f"📊 Tool: {tool_name}")
        logger.info(f"📋 Args: {json.dumps(tool_args, ensure_ascii=False)}")

        success, endpoint_path, session_id = self._get_sse_endpoint(service_url)
        if not success:
            return AsyncMCPResult(
                success=False,
                data="",
                service_name=service_name,
                execution_time=time.time() - start_time,
                error_message="Failed to derive JSON-RPC endpoint from SSE gateway",
            )

        result_queue = queue.Queue()
        listener_thread = threading.Thread(
            target=self._listen_for_result,
            args=(service_url, session_id, result_queue),
        )
        listener_thread.daemon = True
        listener_thread.start()

        time.sleep(0.5)

        try:
            base_url = service_url.replace("/sse", "")
            full_endpoint = urljoin(base_url, endpoint_path)

            mcp_request = {
                "jsonrpc": "2.0",
                "id": int(time.time() * 1000),
                "method": "tools/call",
                "params": {"name": tool_name, "arguments": tool_args},
            }

            headers = {
                "Content-Type": "application/json",
                "Accept": "application/json",
            }

            logger.info(f"📤 POST {full_endpoint}")
            response = requests.post(full_endpoint, json=mcp_request, headers=headers, timeout=10)

            logger.info(f"📊 Status: HTTP {response.status_code}")

            if response.status_code == 202:
                logger.info("✅ Request accepted — waiting on SSE…")

                try:
                    result_type, result_data = result_queue.get(timeout=self.result_timeout)

                    execution_time = time.time() - start_time

                    if result_type == "success":
                        content = self._extract_content_from_response(result_data)
                        if content and len(content.strip()) > 10:
                            logger.info(f"✅ {service_name}: async OK")
                            return AsyncMCPResult(
                                success=True,
                                data=content,
                                service_name=service_name,
                                execution_time=execution_time,
                                session_id=session_id,
                            )

                        return AsyncMCPResult(
                            success=False,
                            data="",
                            service_name=service_name,
                            execution_time=execution_time,
                            session_id=session_id,
                            error_message="Empty MCP payload",
                        )

                    return AsyncMCPResult(
                        success=False,
                        data="",
                        service_name=service_name,
                        execution_time=execution_time,
                        session_id=session_id,
                        error_message=str(result_data),
                    )

                except queue.Empty:
                    return AsyncMCPResult(
                        success=False,
                        data="",
                        service_name=service_name,
                        execution_time=time.time() - start_time,
                        session_id=session_id,
                        error_message="Timed out waiting for async MCP result",
                    )

            if response.status_code == 200:
                try:
                    data = response.json()
                    content = self._extract_content_from_response(data)
                    execution_time = time.time() - start_time

                    return AsyncMCPResult(
                        success=bool(content and len(content.strip()) > 10),
                        data=content or "",
                        service_name=service_name,
                        execution_time=execution_time,
                        session_id=session_id,
                        error_message=None if content else "Empty response body",
                    )
                except json.JSONDecodeError:
                    content = response.text
                    return AsyncMCPResult(
                        success=len(content.strip()) > 10,
                        data=content,
                        service_name=service_name,
                        execution_time=time.time() - start_time,
                        session_id=session_id,
                    )

            return AsyncMCPResult(
                success=False,
                data="",
                service_name=service_name,
                execution_time=time.time() - start_time,
                session_id=session_id,
                error_message=f"HTTP {response.status_code}: {response.text[:200]}",
            )

        except Exception as e:
            return AsyncMCPResult(
                success=False,
                data="",
                service_name=service_name,
                execution_time=time.time() - start_time,
                session_id=session_id,
                error_message=f"Request error: {str(e)}",
            )

    def _extract_content_from_response(self, response_data: Any) -> Optional[str]:
        try:
            if isinstance(response_data, str):
                return response_data

            if isinstance(response_data, dict):
                if "result" in response_data:
                    result = response_data["result"]

                    if "content" in result and isinstance(result["content"], list):
                        contents = []
                        for item in result["content"]:
                            if isinstance(item, dict) and "text" in item:
                                contents.append(item["text"])
                            elif isinstance(item, str):
                                contents.append(item)
                        if contents:
                            return "\n".join(contents)

                    for field in ["text", "data", "message"]:
                        if field in result and result[field]:
                            return str(result[field])

                    if isinstance(result, str):
                        return result

                if "error" in response_data:
                    error = response_data["error"]
                    if isinstance(error, dict) and "message" in error:
                        return f"MCP error: {error['message']}"
                    return f"MCP error: {str(error)}"

                for field in ["content", "data", "text", "message", "response"]:
                    if field in response_data and response_data[field]:
                        content = response_data[field]
                        if isinstance(content, list):
                            return "\n".join(str(item) for item in content if item)
                        return str(content)

            return json.dumps(response_data, ensure_ascii=False, indent=2)

        except Exception as e:
            logger.warning(f"⚠️ Payload normalization failed: {e}")
            return str(response_data) if response_data else None


async_mcp_client = AsyncMCPClient()


def call_fetch_mcp_async(url: str, max_length: int = 5000) -> AsyncMCPResult:
    return async_mcp_client.call_mcp_service_async(
        "fetch",
        "fetch",
        {"url": url, "max_length": max_length},
    )


def call_deepwiki_mcp_async(url: str, mode: str = "aggregate") -> AsyncMCPResult:
    return async_mcp_client.call_mcp_service_async(
        "deepwiki",
        "deepwiki_fetch",
        {"url": url, "mode": mode},
    )


if __name__ == "__main__":
    print("🧪 Smoke test: async MCP client")
    print("=" * 50)

    print("Fetch MCP…")
    result = call_fetch_mcp_async("https://example.com")
    print(f"ok={result.success}")
    print(f"bytes={len(result.data) if result.data else 0}")
    print(f"elapsed={result.execution_time:.2f}s")
    if result.error_message:
        print(f"err={result.error_message}")

    print("\n" + "-" * 30)

    print("DeepWiki MCP…")
    result = call_deepwiki_mcp_async("https://deepwiki.org/openai/openai-python")
    print(f"ok={result.success}")
    print(f"bytes={len(result.data) if result.data else 0}")
    print(f"elapsed={result.execution_time:.2f}s")
    if result.error_message:
        print(f"err={result.error_message}")

    print("\n✅ Smoke test finished")
