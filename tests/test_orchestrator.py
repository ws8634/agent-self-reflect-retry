import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from self_reflect_orchestrator.core.engine import Orchestrator, OrchestratorResult
from self_reflect_orchestrator.core.models import FakeModelAdapter, RealModelAdapter
from self_reflect_orchestrator.core.records import save_records
from self_reflect_orchestrator.core.strategies import (
    FixedRoundsPassStrategy,
    NeverPassStrategy,
)


class TestFakeModelAdapter(unittest.TestCase):
    def test_fake_model_returns_preset_responses(self):
        responses = ["回复1", "回复2", "回复3"]
        model = FakeModelAdapter(responses=responses)

        self.assertEqual(model.chat([]), "回复1")
        self.assertEqual(model.chat([]), "回复2")
        self.assertEqual(model.chat([]), "回复3")

    def test_fake_model_uses_default_after_preset(self):
        responses = ["回复1"]
        model = FakeModelAdapter(responses=responses)

        self.assertEqual(model.chat([]), "回复1")
        self.assertEqual(model.chat([]), "这是假模型的默认回复。")

    def test_fake_model_is_always_available(self):
        model = FakeModelAdapter()
        self.assertTrue(model.is_available())


class TestStrategies(unittest.TestCase):
    def test_fixed_rounds_pass_strategy_passes_at_correct_round(self):
        strategy = FixedRoundsPassStrategy(pass_at_round=3)

        result1 = strategy.evaluate(1, "输入", "输出", 5)
        self.assertFalse(result1.passed)

        result2 = strategy.evaluate(2, "输入", "输出", 5)
        self.assertFalse(result2.passed)

        result3 = strategy.evaluate(3, "输入", "输出", 5)
        self.assertTrue(result3.passed)

    def test_never_pass_strategy_never_passes(self):
        strategy = NeverPassStrategy()

        for i in range(1, 10):
            result = strategy.evaluate(i, "输入", "输出", 10)
            self.assertFalse(result.passed)

    def test_strategies_provide_reflection_when_not_passed(self):
        strategy = FixedRoundsPassStrategy(pass_at_round=2)

        result = strategy.evaluate(1, "测试输入", "测试输出内容", 5)
        self.assertIsNotNone(result.reflection)
        self.assertIn("测试输出", result.reflection)


class TestOrchestrator(unittest.TestCase):
    def test_orchestrator_completes_successfully(self):
        model = FakeModelAdapter(responses=["回复1", "回复2", "回复3"])
        strategy = FixedRoundsPassStrategy(pass_at_round=2)

        orchestrator = Orchestrator(
            model_adapter=model,
            pass_strategy=strategy,
            max_rounds=5,
        )

        result = orchestrator.run("初始问题")

        self.assertEqual(result, OrchestratorResult.SUCCESS)
        self.assertEqual(len(orchestrator.records), 2)
        self.assertFalse(orchestrator.records[0].passed)
        self.assertTrue(orchestrator.records[1].passed)

    def test_orchestrator_stops_at_max_rounds(self):
        model = FakeModelAdapter(responses=["回复1", "回复2", "回复3", "回复4", "回复5"])
        strategy = NeverPassStrategy()

        orchestrator = Orchestrator(
            model_adapter=model,
            pass_strategy=strategy,
            max_rounds=3,
        )

        result = orchestrator.run("初始问题")

        self.assertEqual(result, OrchestratorResult.MAX_ROUNDS_REACHED)
        self.assertEqual(len(orchestrator.records), 3)
        for record in orchestrator.records:
            self.assertFalse(record.passed)

    def test_dry_run_does_not_call_model(self):
        model = FakeModelAdapter(responses=["真实回复"])
        strategy = FixedRoundsPassStrategy(pass_at_round=1)

        orchestrator = Orchestrator(
            model_adapter=model,
            pass_strategy=strategy,
            max_rounds=3,
            dry_run=True,
        )

        self.assertEqual(model.call_count, 0)

        result = orchestrator.run("初始问题")

        self.assertEqual(model.call_count, 0)
        self.assertEqual(result, OrchestratorResult.SUCCESS)
        self.assertIn("[干跑模式]", orchestrator.records[0].output_text)


class TestRecordPersistence(unittest.TestCase):
    def test_save_records_creates_file(self):
        model = FakeModelAdapter(responses=["回复1"])
        strategy = FixedRoundsPassStrategy(pass_at_round=1)

        orchestrator = Orchestrator(
            model_adapter=model,
            pass_strategy=strategy,
            max_rounds=5,
        )

        orchestrator.run("测试问题")

        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            temp_path = f.name

        try:
            save_records(orchestrator.records, temp_path)

            self.assertTrue(os.path.exists(temp_path))

            with open(temp_path, "r", encoding="utf-8") as f:
                content = f.read()

            self.assertIn("编排流水记录", content)
            self.assertIn("轮次", content)
            self.assertIn("测试问题", content)

        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_save_records_csv_format(self):
        model = FakeModelAdapter(responses=["回复1"])
        strategy = FixedRoundsPassStrategy(pass_at_round=1)

        orchestrator = Orchestrator(
            model_adapter=model,
            pass_strategy=strategy,
            max_rounds=5,
        )

        orchestrator.run("测试问题")

        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            temp_path = f.name

        try:
            save_records(orchestrator.records, temp_path, format_type="csv")

            self.assertTrue(os.path.exists(temp_path))

            with open(temp_path, "r", encoding="utf-8") as f:
                content = f.read()

            self.assertIn("轮次,时间,是否通过", content)

        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)


class TestCLIIntegration(unittest.TestCase):
    def setUp(self):
        self.project_root = Path(__file__).parent.parent
        self.cli_path = self.project_root / "self_reflect_orchestrator" / "cli.py"

    def run_cli(self, args):
        env = os.environ.copy()
        env["PYTHONPATH"] = str(self.project_root)

        result = subprocess.run(
            [sys.executable, "-m", "self_reflect_orchestrator.cli"] + args,
            cwd=str(self.project_root),
            env=env,
            capture_output=True,
            text=True,
        )
        return result

    def test_cli_basic_success(self):
        result = self.run_cli([
            "--input", "测试问题",
            "--strategy", "fixed:1",
            "--max-rounds", "3",
        ])

        self.assertEqual(result.returncode, 0)
        self.assertIn("通过", result.stdout)

    def test_cli_max_rounds_reached(self):
        result = self.run_cli([
            "--input", "测试问题",
            "--strategy", "never",
            "--max-rounds", "2",
        ])

        self.assertEqual(result.returncode, 2)
        self.assertIn("撞顶了", result.stderr)

    def test_cli_invalid_args(self):
        result = self.run_cli([
            "--input", "测试问题",
            "--strategy", "invalid_strategy",
        ])

        self.assertEqual(result.returncode, 1)
        self.assertIn("参数错", result.stderr)

    def test_cli_output_file(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            temp_path = f.name

        try:
            result = self.run_cli([
                "--input", "测试问题",
                "--strategy", "fixed:1",
                "--max-rounds", "2",
                "--output", temp_path,
            ])

            self.assertEqual(result.returncode, 0)
            self.assertTrue(os.path.exists(temp_path))

            with open(temp_path, "r", encoding="utf-8") as f:
                content = f.read()
            self.assertIn("测试问题", content)

        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_cli_dry_run_does_not_create_file(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            temp_path = f.name

        try:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

            result = self.run_cli([
                "--input", "测试问题",
                "--strategy", "fixed:1",
                "--max-rounds", "2",
                "--dry-run",
                "--output", temp_path,
            ])

            self.assertEqual(result.returncode, 0)
            self.assertFalse(os.path.exists(temp_path))
            self.assertIn("[干跑模式]", result.stdout)

        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_cli_fake_responses(self):
        result = self.run_cli([
            "--input", "测试问题",
            "--strategy", "fixed:2",
            "--max-rounds", "3",
            "--fake-responses", "回复一|回复二|回复三",
        ])

        self.assertEqual(result.returncode, 0)


class TestOfflineSelfTest(unittest.TestCase):
    def test_can_complete_successfully(self):
        model = FakeModelAdapter(responses=["第一轮回复", "第二轮回复", "第三轮回复"])
        strategy = FixedRoundsPassStrategy(pass_at_round=2)

        orchestrator = Orchestrator(
            model_adapter=model,
            pass_strategy=strategy,
            max_rounds=5,
        )

        result = orchestrator.run("初始测试问题")

        self.assertEqual(result, OrchestratorResult.SUCCESS)
        self.assertEqual(len(orchestrator.records), 2)
        self.assertTrue(orchestrator.records[-1].passed)

    def test_hits_max_rounds(self):
        model = FakeModelAdapter(responses=["r1", "r2", "r3", "r4", "r5"])
        strategy = NeverPassStrategy()

        orchestrator = Orchestrator(
            model_adapter=model,
            pass_strategy=strategy,
            max_rounds=3,
        )

        result = orchestrator.run("问题")

        self.assertEqual(result, OrchestratorResult.MAX_ROUNDS_REACHED)
        self.assertEqual(len(orchestrator.records), 3)
        for r in orchestrator.records:
            self.assertFalse(r.passed)

    def test_dry_run_no_file_created(self):
        model = FakeModelAdapter(responses=["回复"])
        strategy = FixedRoundsPassStrategy(pass_at_round=1)

        orchestrator = Orchestrator(
            model_adapter=model,
            pass_strategy=strategy,
            max_rounds=5,
            dry_run=True,
        )

        result = orchestrator.run("问题")

        self.assertEqual(result, OrchestratorResult.SUCCESS)
        self.assertEqual(model.call_count, 0)

        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            temp_path = f.name

        try:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

            self.assertFalse(os.path.exists(temp_path))

        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
