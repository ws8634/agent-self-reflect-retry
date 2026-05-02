from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class PassResult:
    passed: bool
    reason: str
    reflection: Optional[str] = None


class BasePassStrategy(ABC):
    @abstractmethod
    def evaluate(
        self,
        round_number: int,
        input_text: str,
        output_text: str,
        max_rounds: int,
    ) -> PassResult:
        pass

    @abstractmethod
    def should_stop(self, round_number: int, max_rounds: int) -> bool:
        pass


class FixedRoundsPassStrategy(BasePassStrategy):
    def __init__(self, pass_at_round: int = 1):
        if pass_at_round < 1:
            raise ValueError("pass_at_round 必须大于等于 1")
        self._pass_at_round = pass_at_round

    def evaluate(
        self,
        round_number: int,
        input_text: str,
        output_text: str,
        max_rounds: int,
    ) -> PassResult:
        if round_number >= self._pass_at_round:
            return PassResult(
                passed=True,
                reason=f"到达指定轮次 {self._pass_at_round}，自动放行",
            )
        return PassResult(
            passed=False,
            reason=f"未到达放行轮次，当前: {round_number}, 目标: {self._pass_at_round}",
            reflection=f"第 {round_number} 轮结果未通过检查，需要继续优化。输出内容: {output_text[:100] if len(output_text) > 100 else output_text}",
        )

    def should_stop(self, round_number: int, max_rounds: int) -> bool:
        return round_number >= self._pass_at_round


class NeverPassStrategy(BasePassStrategy):
    def evaluate(
        self,
        round_number: int,
        input_text: str,
        output_text: str,
        max_rounds: int,
    ) -> PassResult:
        return PassResult(
            passed=False,
            reason="策略设置为永不放行，直到轮数用尽",
            reflection=f"第 {round_number} 轮评估：策略要求继续运行直到轮数用尽。当前输出: {output_text[:100] if len(output_text) > 100 else output_text}",
        )

    def should_stop(self, round_number: int, max_rounds: int) -> bool:
        return False


class KeywordMatchStrategy(BasePassStrategy):
    def __init__(self, success_keywords: list):
        if not success_keywords:
            raise ValueError("success_keywords 不能为空")
        self._success_keywords = success_keywords

    def evaluate(
        self,
        round_number: int,
        input_text: str,
        output_text: str,
        max_rounds: int,
    ) -> PassResult:
        for keyword in self._success_keywords:
            if keyword in output_text:
                return PassResult(
                    passed=True,
                    reason=f"输出包含成功关键词: {keyword}",
                )
        return PassResult(
            passed=False,
            reason=f"输出未包含任一成功关键词: {self._success_keywords}",
            reflection=f"第 {round_number} 轮结果未通过检查。输出中缺少关键词 {self._success_keywords}。当前输出: {output_text[:150] if len(output_text) > 150 else output_text}",
        )

    def should_stop(self, round_number: int, max_rounds: int) -> bool:
        return False
