import os
from abc import ABC, abstractmethod
from typing import List, Optional


class BaseModelAdapter(ABC):
    @abstractmethod
    def chat(self, messages: List[dict], **kwargs) -> str:
        pass

    @abstractmethod
    def is_available(self) -> bool:
        pass


class FakeModelAdapter(BaseModelAdapter):
    def __init__(self, responses: Optional[List[str]] = None):
        self._responses = responses or []
        self._call_count = 0
        self._default_response = "这是假模型的默认回复。"

    def chat(self, messages: List[dict], **kwargs) -> str:
        if self._call_count < len(self._responses):
            response = self._responses[self._call_count]
        else:
            response = self._default_response
        self._call_count += 1
        return response

    def is_available(self) -> bool:
        return True

    def reset(self):
        self._call_count = 0

    @property
    def call_count(self):
        return self._call_count


class RealModelAdapter(BaseModelAdapter):
    REQUIRED_ENV_VARS = ["LLM_API_KEY", "LLM_BASE_URL"]

    def __init__(self, model: Optional[str] = None):
        self._model = model or os.getenv("LLM_MODEL", "gpt-3.5-turbo")
        self._api_key = os.getenv("LLM_API_KEY")
        self._base_url = os.getenv("LLM_BASE_URL")
        self._client = None

    def is_available(self) -> bool:
        return all(os.getenv(var) for var in self.REQUIRED_ENV_VARS)

    def _ensure_client(self):
        if not self.is_available():
            raise RuntimeError(
                f"缺少必要的环境变量: {', '.join(self.REQUIRED_ENV_VARS)}"
            )
        if self._client is None:
            try:
                from openai import OpenAI

                self._client = OpenAI(
                    api_key=self._api_key,
                    base_url=self._base_url,
                )
            except ImportError:
                raise RuntimeError(
                    "需要安装 openai 库才能使用真实模型: pip install openai"
                )

    def chat(self, messages: List[dict], **kwargs) -> str:
        self._ensure_client()
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=messages,
                **kwargs,
            )
            return response.choices[0].message.content or ""
        except Exception as e:
            raise RuntimeError(f"模型调用失败: {str(e)}") from e
