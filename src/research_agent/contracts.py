"""拒绝不确定的输入，持久化身份采用规范 JSON，绝不依赖字典顺序。"""

from __future__ import annotations
import hashlib
import json
import math
from pydantic import BaseModel, ConfigDict


class Error(ValueError):
    """Stable boundary code. Never echo provider bodies."""


def require(ok, code):
    if not ok:
        raise Error(code)


def dump(obj):
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    )


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(obj):
    return sha(dump(obj).encode())


def strict(raw, limit=65536):
    def unique(pairs):
        obj = {}
        for k, v in pairs:
            require(k not in obj, "DUPLICATE_KEY")
            obj[k] = v
        return obj

    def number(s):
        require(
            len(s) <= 30 and abs(float(s)) <= 1e15 and math.isfinite(float(s)),
            "NUMBER_RANGE",
        )
        if "e" in s.lower():
            require(abs(int(s.lower().split("e")[1])) <= 30, "NUMBER_RANGE")
        return float(s) if "." in s or "e" in s.lower() else int(s)

    def inspect(x, d=0):
        require(d <= 16, "DEPTH")
        if isinstance(x, (list, dict)):
            require(len(x) <= 128, "CONTAINER_LIMIT")
            for v in x.values() if isinstance(x, dict) else x:
                inspect(v, d + 1)

    try:
        if isinstance(raw, bytes):
            raw = raw.decode("utf8")
        require(type(raw) is str and len(raw.encode()) <= limit, "BYTE_LIMIT")
        obj = json.loads(
            raw,
            object_pairs_hook=unique,
            parse_int=number,
            parse_float=number,
            parse_constant=number,
        )
        require(type(obj) is dict, "OBJECT_REQUIRED")
        inspect(obj)
        dump(obj).encode()
        return obj
    except Error:
        raise
    except (ValueError, TypeError, OverflowError, RecursionError) as e:
        raise Error("INVALID_JSON") from e


class Schema(BaseModel):
    model_config = ConfigDict(
        strict=True, extra="forbid", frozen=True, allow_inf_nan=False
    )
