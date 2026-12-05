import copy
from functools import lru_cache
import json

import httpx


ENDPOINT = "https://mcp.basaltu.com.br/mcp"
HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
}


def _response_payload(body):
    messages = []
    for line in body.splitlines():
        if line.startswith("data:"):
            data = line[5:].strip()
            if data:
                messages.append(json.loads(data))
    if not messages:
        raise ValueError("Basaltu não retornou uma resposta MCP.")
    message = messages[-1]
    if message.get("error"):
        raise ValueError(message["error"].get("message", "Erro MCP do Basaltu."))
    result = message.get("result", message)
    if isinstance(result, dict):
        if result.get("isError"):
            content = result.get("content") or []
            message = " ".join(str(item.get("text", "")) for item in content if isinstance(item, dict))
            raise ValueError(message or "Erro na ferramenta Basaltu.")
        if "structuredContent" in result:
            return result["structuredContent"]
        content = result.get("content")
        if isinstance(content, list):
            texts = [
                item["text"] for item in content
                if isinstance(item, dict) and isinstance(item.get("text"), str)
            ]
            for text in texts:
                try:
                    return json.loads(text)
                except json.JSONDecodeError:
                    continue
            if texts:
                return {"text": "\n".join(texts)}
    return result


@lru_cache(maxsize=128)
def _cached_call(name, arguments_json, timeout):
    try:
        response = httpx.post(
            ENDPOINT,
            headers=HEADERS,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": name, "arguments": json.loads(arguments_json)},
            },
            timeout=timeout,
        )
        response.raise_for_status()
        return _response_payload(response.text)
    except httpx.TimeoutException:
        return {"erro": "Pesquisa Basaltu excedeu o tempo limite."}
    except Exception:
        return {"erro": "Pesquisa Basaltu indisponível no momento."}


def call_tool(name, arguments, timeout=8.0):
    arguments_json = json.dumps(arguments, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return copy.deepcopy(_cached_call(name, arguments_json, float(timeout)))
