"""เรียก Ollama /api/chat แบบ structured output พร้อม retry เมื่อ JSON ไม่ผ่าน schema"""

from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.config import settings

T = TypeVar("T", bound=BaseModel)

MAX_RETRIES = 2
TIMEOUT_SECONDS = 300


class LLMError(Exception):
    pass


def _chat(client: httpx.Client, messages: list[dict], schema: dict) -> str:
    response = client.post(
        f"{settings.ollama_url}/api/chat",
        json={
            "model": settings.ollama_model,
            "messages": messages,
            "format": schema,
            "think": False,
            "stream": False,
            # ค่าเริ่มต้นของ Ollama (4096) ตัด transcript ยาว ๆ ทิ้งโดยไม่แจ้ง error
            "options": {"temperature": 0, "seed": 42, "num_ctx": 12288},
        },
    )
    response.raise_for_status()
    return response.json()["message"]["content"]


def chat_json(messages: list[dict], model: type[T]) -> T:
    messages = list(messages)
    schema = model.model_json_schema()
    with httpx.Client(timeout=TIMEOUT_SECONDS) as client:
        for attempt in range(MAX_RETRIES + 1):
            try:
                content = _chat(client, messages, schema)
            except httpx.HTTPError as exc:
                raise LLMError(f"เรียก Ollama ไม่สำเร็จ: {exc!r}") from exc
            try:
                return model.model_validate_json(content)
            except ValidationError as exc:
                if attempt == MAX_RETRIES:
                    raise LLMError(
                        f"LLM ตอบ JSON ไม่ตรง schema หลังลอง {MAX_RETRIES + 1} ครั้ง: {exc}"
                    ) from exc
                messages += [
                    {"role": "assistant", "content": content},
                    {"role": "user", "content": f"แก้ JSON ให้ถูกตาม schema: {exc}"},
                ]
    raise AssertionError("unreachable")
