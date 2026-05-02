import csv
import io
from typing import List

from .engine import RoundRecord


def format_records_as_plain_text(records: List[RoundRecord]) -> str:
    output = io.StringIO()

    output.write("=" * 80 + "\n")
    output.write("编排流水记录\n")
    output.write("=" * 80 + "\n\n")

    for record in records:
        output.write("-" * 60 + "\n")
        output.write(f"【轮次】 {record.round_number}\n")
        output.write(f"【时间】 {record.timestamp}\n")
        output.write(f"【是否通过】 {'是' if record.passed else '否'}\n")
        output.write(f"【原因】 {record.reason}\n")
        output.write("-" * 60 + "\n")
        output.write(f"【输入摘要】\n{record.input_text}\n\n")
        output.write(f"【输出】\n{record.output_text}\n\n")
        if record.reflection:
            output.write(f"【反思】\n{record.reflection}\n\n")

    output.write("=" * 80 + "\n")
    output.write(f"总计 {len(records)} 轮\n")

    passed_count = sum(1 for r in records if r.passed)
    output.write(f"通过轮次: {passed_count}\n")
    output.write("=" * 80 + "\n")

    return output.getvalue()


def format_records_as_csv(records: List[RoundRecord]) -> str:
    output = io.StringIO()

    if not records:
        return ""

    fieldnames = [
        "轮次",
        "时间",
        "是否通过",
        "原因",
        "输入摘要",
        "输出",
        "反思",
    ]

    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()

    for record in records:
        writer.writerow({
            "轮次": record.round_number,
            "时间": record.timestamp,
            "是否通过": "是" if record.passed else "否",
            "原因": record.reason,
            "输入摘要": record.input_text,
            "输出": record.output_text,
            "反思": record.reflection or "",
        })

    return output.getvalue()


def save_records(
    records: List[RoundRecord],
    file_path: str,
    format_type: str = "plain",
) -> None:
    if format_type == "csv":
        content = format_records_as_csv(records)
    else:
        content = format_records_as_plain_text(records)

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(content)


def load_records(file_path: str) -> List[RoundRecord]:
    raise NotImplementedError("从文件加载记录功能暂不支持")
