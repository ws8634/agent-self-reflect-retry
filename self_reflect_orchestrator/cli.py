#!/usr/bin/env python3
import argparse
import os
import sys
from enum import Enum, auto
from typing import Optional

from self_reflect_orchestrator.core.engine import Orchestrator, OrchestratorResult
from self_reflect_orchestrator.core.models import (
    BaseModelAdapter,
    FakeModelAdapter,
    RealModelAdapter,
)
from self_reflect_orchestrator.core.records import save_records
from self_reflect_orchestrator.core.strategies import (
    BasePassStrategy,
    FixedRoundsPassStrategy,
    KeywordMatchStrategy,
    NeverPassStrategy,
)


EXIT_CODE_SUCCESS = 0
EXIT_CODE_INVALID_ARGS = 1
EXIT_CODE_MAX_ROUNDS_REACHED = 2
EXIT_CODE_MODEL_ERROR = 3


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="LLM 自反思重试编排器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 使用假模型，第2轮放行，最多5轮
  python -m self_reflect_orchestrator.cli --input "测试问题" --strategy fixed:2 --max-rounds 5

  # 干跑模式，只出计划不实际调用
  python -m self_reflect_orchestrator.cli --input "测试" --dry-run --max-rounds 3

  # 使用真实模型（需要设置环境变量）
  export LLM_API_KEY=your-key
  export LLM_BASE_URL=https://api.example.com
  python -m self_reflect_orchestrator.cli --input "问题" --model real --strategy never --max-rounds 5

  # 输出到指定文件
  python -m self_reflect_orchestrator.cli --input "问题" --output ./result.txt
        """,
    )

    parser.add_argument(
        "--input",
        "-i",
        type=str,
        required=True,
        help="初始输入问题",
    )

    parser.add_argument(
        "--max-rounds",
        "-r",
        type=int,
        default=5,
        help="最大轮数 (默认: 5)",
    )

    parser.add_argument(
        "--dry-run",
        "-d",
        action="store_true",
        help="干跑模式：只出计划，不真实调用模型，不落流水文件",
    )

    parser.add_argument(
        "--output",
        "-o",
        type=str,
        default=None,
        help="流水记录输出文件路径 (默认: 不保存)",
    )

    parser.add_argument(
        "--model",
        "-m",
        type=str,
        default="fake",
        choices=["fake", "real"],
        help="模型适配器选择: fake(假模型, 默认), real(真实模型)",
    )

    parser.add_argument(
        "--strategy",
        "-s",
        type=str,
        default="fixed:1",
        help="""通过策略:
        - fixed:N  - 第N轮自动放行 (例如 fixed:2)
        - never    - 永不放行，直到轮数用尽
        - keyword:关键词1,关键词2 - 输出包含任一关键词即放行""",
    )

    parser.add_argument(
        "--fake-responses",
        type=str,
        default=None,
        help="假模型的预设回复列表，用 | 分隔，例如 '回复1|回复2|回复3'",
    )

    parser.add_argument(
        "--format",
        "-f",
        type=str,
        default="plain",
        choices=["plain", "csv"],
        help="输出格式: plain(纯文本, 默认), csv",
    )

    return parser


def parse_strategy(strategy_spec: str) -> BasePassStrategy:
    spec = strategy_spec.strip().lower()

    if spec.startswith("fixed:"):
        try:
            round_num = int(spec.split(":", 1)[1])
            return FixedRoundsPassStrategy(pass_at_round=round_num)
        except ValueError:
            print(f"参数错: fixed 策略格式错误，应为 fixed:N，例如 fixed:2", file=sys.stderr)
            sys.exit(EXIT_CODE_INVALID_ARGS)

    elif spec == "never":
        return NeverPassStrategy()

    elif spec.startswith("keyword:"):
        keywords_part = spec.split(":", 1)[1]
        keywords = [k.strip() for k in keywords_part.split(",") if k.strip()]
        if not keywords:
            print(f"参数错: keyword 策略需要至少一个关键词", file=sys.stderr)
            sys.exit(EXIT_CODE_INVALID_ARGS)
        return KeywordMatchStrategy(success_keywords=keywords)

    else:
        print(f"参数错: 未知的策略 '{strategy_spec}'", file=sys.stderr)
        sys.exit(EXIT_CODE_INVALID_ARGS)


def build_model(
    model_type: str,
    fake_responses: Optional[str] = None,
) -> BaseModelAdapter:
    if model_type == "fake":
        responses = []
        if fake_responses:
            responses = [r.strip() for r in fake_responses.split("|") if r.strip()]
        return FakeModelAdapter(responses=responses)

    elif model_type == "real":
        model = RealModelAdapter()
        if not model.is_available():
            print(
                f"参数错: 真实模型需要设置环境变量: {', '.join(RealModelAdapter.REQUIRED_ENV_VARS)}",
                file=sys.stderr,
            )
            sys.exit(EXIT_CODE_INVALID_ARGS)
        return model

    else:
        print(f"参数错: 未知的模型类型 '{model_type}'", file=sys.stderr)
        sys.exit(EXIT_CODE_INVALID_ARGS)


def main():
    parser = build_argument_parser()
    args = parser.parse_args()

    if args.max_rounds < 1:
        print(f"参数错: 最大轮数必须大于等于 1", file=sys.stderr)
        sys.exit(EXIT_CODE_INVALID_ARGS)

    try:
        strategy = parse_strategy(args.strategy)
    except Exception as e:
        print(f"参数错: 策略解析失败 - {str(e)}", file=sys.stderr)
        sys.exit(EXIT_CODE_INVALID_ARGS)

    try:
        model = build_model(args.model, args.fake_responses)
    except Exception as e:
        print(f"参数错: 模型初始化失败 - {str(e)}", file=sys.stderr)
        sys.exit(EXIT_CODE_INVALID_ARGS)

    orchestrator = Orchestrator(
        model_adapter=model,
        pass_strategy=strategy,
        max_rounds=args.max_rounds,
        dry_run=args.dry_run,
    )

    if args.dry_run:
        print("[干跑模式] 仅模拟运行，不真实调用模型，不保存流水文件")

    result = orchestrator.run(args.input)

    if args.output and not args.dry_run:
        try:
            save_records(
                records=orchestrator.records,
                file_path=args.output,
                format_type=args.format,
            )
            print(f"流水记录已保存到: {args.output}")
        except Exception as e:
            print(f"参数错: 保存文件失败 - {str(e)}", file=sys.stderr)
            sys.exit(EXIT_CODE_INVALID_ARGS)

    for record in orchestrator.records:
        status = "通过" if record.passed else "未通过"
        print(f"[轮次 {record.round_number}] {status} - {record.reason}")

    if result == OrchestratorResult.SUCCESS:
        print("编排完成：任务通过")
        sys.exit(EXIT_CODE_SUCCESS)
    elif result == OrchestratorResult.MAX_ROUNDS_REACHED:
        sys.exit(EXIT_CODE_MAX_ROUNDS_REACHED)
    elif result == OrchestratorResult.MODEL_ERROR:
        sys.exit(EXIT_CODE_MODEL_ERROR)
    else:
        sys.exit(EXIT_CODE_INVALID_ARGS)


if __name__ == "__main__":
    main()
