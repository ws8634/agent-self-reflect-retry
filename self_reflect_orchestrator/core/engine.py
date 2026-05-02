import sys
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import List, Optional

from .models import BaseModelAdapter, FakeModelAdapter
from .strategies import BasePassStrategy, PassResult


class OrchestratorResult(Enum):
    SUCCESS = auto()
    MAX_ROUNDS_REACHED = auto()
    MODEL_ERROR = auto()
    INVALID_ARGS = auto()


@dataclass
class RoundRecord:
    round_number: int
    timestamp: str
    input_text: str
    output_text: str
    passed: bool
    reason: str
    reflection: Optional[str] = None

    def to_row(self) -> dict:
        return {
            "轮次": self.round_number,
            "时间": self.timestamp,
            "输入摘要": self.input_text[:50] + "..." if len(self.input_text) > 50 else self.input_text,
            "输出": self.output_text[:200] + "..." if len(self.output_text) > 200 else self.output_text,
            "是否通过": "是" if self.passed else "否",
            "原因": self.reason,
            "反思": self.reflection or "",
        }


class Orchestrator:
    def __init__(
        self,
        model_adapter: BaseModelAdapter,
        pass_strategy: BasePassStrategy,
        max_rounds: int = 5,
        dry_run: bool = False,
    ):
        if max_rounds < 1:
            raise ValueError("max_rounds 必须大于等于 1")
        self._model = model_adapter
        self._strategy = pass_strategy
        self._max_rounds = max_rounds
        self._dry_run = dry_run
        self._records: List[RoundRecord] = []
        self._history_messages: List[dict] = []

    def run(self, initial_input: str) -> OrchestratorResult:
        current_input = initial_input
        self._history_messages = [{"role": "user", "content": initial_input}]

        for round_num in range(1, self._max_rounds + 1):
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            if self._dry_run:
                output_text = f"[干跑模式] 第 {round_num} 轮模拟输出"
            else:
                try:
                    output_text = self._model.chat(self._history_messages)
                except Exception as e:
                    print(f"链路挂: 模型调用失败 - {str(e)}", file=sys.stderr)
                    self._add_record(
                        round_number=round_num,
                        timestamp=timestamp,
                        input_text=current_input,
                        output_text=f"错误: {str(e)}",
                        passed=False,
                        reason=f"模型调用异常: {str(e)}",
                        reflection=None,
                    )
                    return OrchestratorResult.MODEL_ERROR

            pass_result = self._strategy.evaluate(
                round_number=round_num,
                input_text=current_input,
                output_text=output_text,
                max_rounds=self._max_rounds,
            )

            self._add_record(
                round_number=round_num,
                timestamp=timestamp,
                input_text=current_input,
                output_text=output_text,
                passed=pass_result.passed,
                reason=pass_result.reason,
                reflection=pass_result.reflection,
            )

            if pass_result.passed:
                return OrchestratorResult.SUCCESS

            if self._strategy.should_stop(round_num, self._max_rounds):
                return OrchestratorResult.SUCCESS

            if pass_result.reflection:
                self._history_messages.append(
                    {"role": "assistant", "content": output_text}
                )
                current_input = f"上一轮反思: {pass_result.reflection}\n请根据反思优化你的回答。"
                self._history_messages.append({"role": "user", "content": current_input})

        print(f"撞顶了: 已运行 {self._max_rounds} 轮仍未通过", file=sys.stderr)
        return OrchestratorResult.MAX_ROUNDS_REACHED

    def _add_record(
        self,
        round_number: int,
        timestamp: str,
        input_text: str,
        output_text: str,
        passed: bool,
        reason: str,
        reflection: Optional[str],
    ):
        record = RoundRecord(
            round_number=round_number,
            timestamp=timestamp,
            input_text=input_text,
            output_text=output_text,
            passed=passed,
            reason=reason,
            reflection=reflection,
        )
        self._records.append(record)

    @property
    def records(self) -> List[RoundRecord]:
        return self._records.copy()

    @property
    def dry_run(self) -> bool:
        return self._dry_run
