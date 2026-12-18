"""Lossless compiler into policy/4. Never trust a browser-generated paraphrase."""
import re
from typing import Literal
from ..contracts import Schema
from ..tasks import ResearchTask, trusted, slots
from ..science import describe, order
from .repository import demand

METRICS = {"relative_l2": "误差", "runtime_seconds": "耗时"}


class Form(Schema):
    input_mode: Literal["structured"]
    contract: Literal["portfolio/1"]
    intent: Literal["read", "report"]
    retrieval: Literal["bm25", "rrf", "dense"]
    task: ResearchTask

    def compile(self, library):
        task = self.task.model_dump()
        k = task["kind"]
        demand(k != "clarify" and "version" in self.task.model_fields_set, "TASK_REQUIRED", 422)
        v = task["version"]
        reporting = k in ("comparison_report", "report")
        demand((self.intent == "report") == reporting, "INTENT_CONFLICT", 422)
        ids = task.get("records", [])
        demand(len(set(ids)) == len(ids), "DUPLICATE_RECORD", 422)
        rows = [library.get(i, v) for i in ids]
        demand(all(rows), "RECORD_VERSION", 422)
        label = " ".join(ids + [v])
        if k == "qa":
            topic = task["topic"]
            demand(topic.strip() == topic and not re.search(r"[\x00-\x1f]", topic), "TOPIC_REQUIRED", 422)
            q = topic if slots(topic)[2] else topic + " " + v
            task["topic"] = q
            demand(len(q) <= 1200 and trusted(topic)["kind"] == "qa", "ONE_QUESTION", 422)
        elif k == "lookup":
            q = "查询 " + label
        elif k == "filter":
            items = self.task.filters.model_dump(exclude_unset=True)
            demand(None not in items.values(), "EMPTY_VALUE", 422)
            if "record" in items:
                demand(library.get(items["record"], v), "RECORD_VERSION", 422)
            parts = [f"{a}={b}" if a in ("amplitude", "seed", "degree", "n") else b
                     for a,b in items.items()]
            q = ("筛选全部 " if task["complete"] else "筛选 ") + " ".join([v]+parts)
        elif k in ("order", "report"):
            demand(all(i.startswith("P") for i in ids) and ids == sorted(ids), "GRID_ORDER", 422)
            order(rows)
            q = label + (" 收敛阶研究报告" if reporting else " 收敛阶")
        else:
            demand(all(i.startswith("R") for i in ids), "EXPERIMENT_TYPE", 422)
            if k == "statistics":
                demand(len(ids) >= 2, "NEED_SEEDS", 422)
                describe(rows, task["metric"])
                q = "统计 " + label + " " + METRICS[task["metric"]]
            else:
                fields = task["metrics"] if "metrics" in task else [task["metric"]]
                demand(fields == sorted(fields) and (k != "multi" or len(fields)==2), "METRIC_SET", 422)
                names = "和".join(METRICS[m] for m in fields)
                q = (label+" "+names+"比较报告") if reporting else ("比较 "+label+" "+names)
        demand(trusted(q) == task, "LOSSY_CONVERSION", 422)
        return self.model_dump(exclude_unset=True) | {"question": q}


def recheck(body, library):
    if body.get("input_mode") == "structured":
        form = Form.model_validate({k:v for k,v in body.items() if k!="question"})
        demand(form.compile(library)==body, "TASK_MISMATCH")
