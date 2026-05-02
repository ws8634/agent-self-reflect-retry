# LLM 自反思重试编排器

一个支持多轮自反思重试的 LLM 任务编排系统。

## 功能特性

- **多轮自反思**: 任务没过时自动生成反思，下一轮带着反思继续
- **可插拔模型后端**: 内置离线假模型（用于测试），支持真实模型适配器
- **可插拔通过策略**: 同一套主干可挂不同判断逻辑
- **干跑模式**: 只出计划不真实调用
- **流水记录**: 完整记录每轮详情，支持纯文本和 CSV 格式

## 项目结构

```
05-agent-self-reflect-retry/
├── self_reflect_orchestrator/
│   ├── __init__.py
│   ├── cli.py                    # 命令行入口
│   └── core/
│       ├── __init__.py
│       ├── models.py             # 模型适配器（假模型+真模型）
│       ├── strategies.py         # 通过策略
│       ├── engine.py             # 编排引擎
│       └── records.py            # 流水记录格式化
├── tests/
│   ├── __init__.py
│   └── test_orchestrator.py      # 测试用例
├── requirements.txt              # 依赖清单
└── README.md                     # 本文档
```

## 安装依赖

```bash
pip install -r requirements.txt
```

## 运行自测

```bash
python -m pytest tests/test_orchestrator.py -v
```

或者使用 unittest：

```bash
python -m unittest tests.test_orchestrator -v
```

## 命令行使用说明

### 参数说明

| 参数 | 简写 | 说明 | 默认值 |
|------|------|------|--------|
| `--input` | `-i` | 初始输入问题（必填） | - |
| `--max-rounds` | `-r` | 最大轮数 | 5 |
| `--dry-run` | `-d` | 干跑模式：只出计划不真实调用 | False |
| `--output` | `-o` | 流水记录输出文件路径 | 不保存 |
| `--model` | `-m` | 模型选择：`fake` 或 `real` | fake |
| `--strategy` | `-s` | 通过策略 | fixed:1 |
| `--fake-responses` | - | 假模型预设回复，用 \| 分隔 | - |
| `--format` | `-f` | 输出格式：`plain` 或 `csv` | plain |

### 通过策略说明

| 策略格式 | 说明 |
|----------|------|
| `fixed:N` | 第 N 轮自动放行，例如 `fixed:2` 表示第 2 轮通过 |
| `never` | 永不放行，一直跑到轮数用尽 |
| `keyword:词1,词2` | 输出包含任一关键词即放行 |

### 退出码说明

| 退出码 | 含义 | 标准错误行头 |
|--------|------|--------------|
| 0 | 成功通过 | - |
| 1 | 参数错误 | `参数错:` |
| 2 | 轮数撞顶仍未通过 | `撞顶了:` |
| 3 | 模型调用链路异常 | `链路挂:` |

## 最小命令行示例

### 1. 基础运行（假模型，第 1 轮放行）

```bash
python -m self_reflect_orchestrator.cli --input "请解释什么是 Python"
```

### 2. 指定轮数放行（第 3 轮通过，最多 5 轮）

```bash
python -m self_reflect_orchestrator.cli \
    --input "请写一个快速排序算法" \
    --strategy fixed:3 \
    --max-rounds 5
```

### 3. 永不放行策略（跑完所有轮数）

```bash
python -m self_reflect_orchestrator.cli \
    --input "持续优化这个回答" \
    --strategy never \
    --max-rounds 3
```

### 4. 关键词匹配策略

```bash
python -m self_reflect_orchestrator.cli \
    --input "介绍一下机器学习" \
    --strategy "keyword:算法,模型,训练" \
    --max-rounds 5
```

### 5. 干跑模式（不真实调用）

```bash
python -m self_reflect_orchestrator.cli \
    --input "测试问题" \
    --dry-run \
    --max-rounds 3
```

### 6. 保存流水记录到文件

```bash
python -m self_reflect_orchestrator.cli \
    --input "请解释递归" \
    --strategy fixed:2 \
    --max-rounds 3 \
    --output ./result.txt
```

### 7. CSV 格式输出

```bash
python -m self_reflect_orchestrator.cli \
    --input "测试问题" \
    --output ./result.csv \
    --format csv
```

### 8. 自定义假模型回复

```bash
python -m self_reflect_orchestrator.cli \
    --input "问题" \
    --strategy fixed:3 \
    --max-rounds 5 \
    --fake-responses "第一轮回复|第二轮优化|第三轮完成"
```

### 9. 使用真实模型（需要环境变量）

```bash
export LLM_API_KEY="your-api-key"
export LLM_BASE_URL="https://api.openai.com/v1"
export LLM_MODEL="gpt-3.5-turbo"

python -m self_reflect_orchestrator.cli \
    --input "请解释什么是机器学习" \
    --model real \
    --strategy fixed:1
```

## 离线自测三件套

测试用例 `tests/test_orchestrator.py` 中的 `TestOfflineSelfTest` 类包含三个核心断言测试：

1. **能收口**: `test_can_complete_successfully` - 验证任务能在指定轮数内成功通过
2. **撞顶**: `test_hits_max_rounds` - 验证策略永不放行时，系统会在轮数用尽后停止
3. **干跑**: `test_dry_run_no_file_created` - 验证干跑模式不调用真实模型

运行所有测试：

```bash
python -m pytest tests/test_orchestrator.py::TestOfflineSelfTest -v
```

## 使用假模型进行离线测试

假模型 `FakeModelAdapter` 会按预设队列顺序吐出回复，用完后吐默认回复。这对于离线自测非常有用：

```python
from self_reflect_orchestrator import FakeModelAdapter, FixedRoundsPassStrategy, Orchestrator

# 创建假模型，预设三轮回复
model = FakeModelAdapter(responses=[
    "这是第一轮的初步回答",
    "根据反思，这是优化后的回答",
    "最终完成版回答"
])

# 使用第 2 轮放行策略
strategy = FixedRoundsPassStrategy(pass_at_round=2)

orchestrator = Orchestrator(
    model_adapter=model,
    pass_strategy=strategy,
    max_rounds=5
)

result = orchestrator.run("初始问题")
print(f"结果: {result}")
print(f"轮次数: {len(orchestrator.records)}")
```

## 流水记录示例

运行并保存后，`result.txt` 内容示例：

```
================================================================================
编排流水记录
================================================================================

------------------------------------------------------------
【轮次】 1
【时间】 2026-05-02 10:30:00
【是否通过】 否
【原因】 未到达放行轮次，当前: 1, 目标: 2
------------------------------------------------------------
【输入摘要】
请解释什么是 Python

【输出】
这是假模型的默认回复。

【反思】
第 1 轮结果未通过检查，需要继续优化。输出内容: 这是假模型的默认回复。

------------------------------------------------------------
【轮次】 2
【时间】 2026-05-02 10:30:01
【是否通过】 是
【原因】 到达指定轮次 2，自动放行
------------------------------------------------------------
【输入摘要】
上一轮反思: 第 1 轮结果未通过检查...

【输出】
这是假模型的默认回复。

================================================================================
总计 2 轮
通过轮次: 1
================================================================================
```

## 注意事项

1. **默认不联网**: 假模型 `FakeModelAdapter` 是默认选项，完全离线，不会偷偷联网
2. **真实模型需要环境变量**: 使用 `--model real` 前必须设置 `LLM_API_KEY` 和 `LLM_BASE_URL`
3. **干跑模式**: `--dry-run` 不会调用模型，也不会写入输出文件
4. **UTF-8 编码**: 所有输出文件都是 UTF-8 编码，记事本可直接打开
