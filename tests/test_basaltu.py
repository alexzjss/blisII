import json

import httpx

from backend.app import basaltu
from backend.app.agent import _compact_external_results


def test_call_tool_parses_mcp_sse_and_uses_lru_cache(monkeypatch):
    calls = []
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "result": {
            "content": [{
                "type": "text",
                "text": json.dumps({"resultados": [{"norma": "Lei X"}]}),
            }]
        },
    }

    class Response:
        text = f"event: message\ndata: {json.dumps(payload)}\n\n"

        def raise_for_status(self):
            return None

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return Response()

    basaltu._cached_call.cache_clear()
    monkeypatch.setattr(basaltu.httpx, "post", fake_post)
    arguments = {"consulta": "prorrogação", "limite": 3, "resumido": True}

    first = basaltu.call_tool("buscar_legislacao", arguments)
    first["resultados"].clear()
    second = basaltu.call_tool("buscar_legislacao", arguments)

    assert second == {"resultados": [{"norma": "Lei X"}]}
    assert len(calls) == 1
    url, request = calls[0]
    assert url == basaltu.ENDPOINT
    assert request["headers"]["Accept"] == "application/json, text/event-stream"
    assert request["timeout"] == 8.0
    assert request["json"]["method"] == "tools/call"
    assert request["json"]["params"] == {
        "name": "buscar_legislacao", "arguments": arguments
    }
    basaltu._cached_call.cache_clear()


def test_call_tool_returns_fail_soft_timeout(monkeypatch):
    basaltu._cached_call.cache_clear()

    def timeout(*args, **kwargs):
        raise httpx.TimeoutException("timeout")

    monkeypatch.setattr(basaltu.httpx, "post", timeout)
    result = basaltu.call_tool("buscar_legislacao", {"consulta": "lei"})
    assert result == {"erro": "Pesquisa Basaltu excedeu o tempo limite."}
    basaltu._cached_call.cache_clear()


def test_external_law_results_are_compact_and_citable():
    result = _compact_external_results([{
        "norma": "Lei nº 10.406/2002",
        "artigo": "Art. 421",
        "trecho": "**A liberdade contratual** será exercida nos limites da função social.",
        "link": "https://example.test/lei",
    }], "legislacao")

    assert len(result) == 1
    citation = result[0]
    assert citation["id"] == "lei:lei_no_10_406_2002:art_421"
    assert citation["norma"] == "Lei nº 10.406/2002"
    assert citation["artigo"] == "Art. 421"
    assert citation["trecho"] == (
        "A liberdade contratual será exercida nos limites da função social."
    )
    assert citation["external"] is True
    assert citation["source"] == "Basaltu"
    assert citation["link"] == "https://example.test/lei"


def test_external_precedent_results_only_include_returned_labels():
    result = _compact_external_results([{
        "ementa": "Recurso especial",
        "trecho": "Trecho do precedente.",
        "tribunal": "STJ",
        "numero": "REsp 123",
    }], "precedentes")
    assert result[0]["tribunal"] == "STJ"
    assert result[0]["numero"] == "REsp 123"

    result_without_labels = _compact_external_results([{
        "trecho": "Trecho sem identificação retornada.",
    }], "precedentes")
    assert "tribunal" not in result_without_labels[0]
    assert "numero" not in result_without_labels[0]
