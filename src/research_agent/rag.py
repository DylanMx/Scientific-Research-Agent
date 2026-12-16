from pathlib import Path
from functools import lru_cache
from collections import Counter
import os
import json
import re
import math
import uuid
import io
import numpy as np
from .contracts import require, digest, sha, dump

ROOT = Path("data/public_corpus")
LOCK = Path("configs/bge.lock.json")
INSTRUCTION = "为这个句子生成表示以用于检索相关文章："
PAPERS = {
    "02158": (
        "David Zwicker",
        "py-pde: A Python package for solving partial differential equations",
    ),
    "02369": (
        "Tom Gustafsson and G. D. McBain",
        "scikit-fem: A Python package for finite element assembly",
    ),
    "05495": (
        "Nathan Bell, Luke N. Olson, Jacob Schroder and Ben Southworth",
        "PyAMG: Algebraic Multigrid Solvers in Python",
    ),
}


def domain_match(query, hit):
    from .support import criteria, supports

    return any(supports(hit, r) for r in criteria(query))


def filehash(p):
    return sha(p.read_bytes())


def atomic(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(uuid.uuid4().hex + ".tmp")
    with open(tmp, "xb") as f:
        f.write(raw)
    tmp.replace(path)


def local_file(path):
    for part in (path.absolute(),*path.absolute().parents):
        require(not part.is_symlink() and not getattr(part,"is_junction",lambda:False)(),"LINK_DENIED")
    return path

def ingest():
    from pypdf import PdfReader

    docs = []
    blocks = []
    for f in sorted(local_file(ROOT).iterdir()):
        local_file(f)
        require(
            f.is_file() and not f.is_symlink() and f.suffix in (".md", ".pdf"),
            "UNSAFE_SOURCE",
        )
        pdf = f.suffix == ".pdf"
        k = f.stem
        if pdf:
            author, title = PAPERS[k]
            texts = [p.extract_text() for p in PdfReader(f).pages]
            require("Attribution 4.0" in texts[0], "LICENSE")
        else:
            raw = f.read_text(encoding="utf8")
            author, title = "Project notes (AI-assisted)", raw.splitlines()[0][2:]
            texts = raw.split("\n\n")[1:]
        doc = dict(
            doc=k,
            version="v2" if k == "policy2" else "v1",
            sha=filehash(f),
            title=title,
            author=author,
            url="https://joss.theoj.org/papers/10.21105/joss." + k + ".pdf"
            if pdf
            else f.as_posix(),
            license="CC BY 4.0" if pdf else "project original, release pending",
            date="2026-12-12",
            origin="PUBLIC_SOURCE" if pdf else "ORIGINAL_NOTE",
            remote=not pdf,
            diagnostics=[],
        )
        for i, t in enumerate(texts, 1):
            flags = []
            if not t.strip():
                flags.append("empty")
            if pdf:
                flags += [
                    "physical page, extracted text only",
                    "sidebar order/header/footer uncertain",
                    "math and tables unchecked",
                ]
                if i == len(texts):
                    flags.append("last page: exclude references")
            usable = bool(t.strip()) and (not pdf or i < len(texts))
            doc["diagnostics"].append(
                dict(number=i, chars=len(t), flags=flags, usable=usable)
            )
            if usable:
                blocks.append(
                    dict(
                        doc=k,
                        version=doc["version"],
                        anchor=("page" if pdf else "para") + str(i),
                        text=t,
                        source_hash=doc["sha"],
                        remote=not pdf,
                    )
                )
        docs.append(doc)
    require(len(set(d["sha"] for d in docs)) == len(docs), "DUPLICATE_DOC")
    return docs, blocks


def chunk(blocks, strategy):
    require(strategy in ("fixed", "structure"), "CHUNK_POLICY")
    rows = []
    for b in blocks:
        text = b["text"]
        spans = (
            [(0, len(text))]
            if strategy == "fixed"
            else [m.span() for m in re.finditer(r".+?(?=\n\n|\Z)", text, re.S)]
        )
        for left, right in spans:
            limit, overlap = (160, 32) if strategy == "fixed" else (300, 0)
            while left < right:
                end = min(left + limit, right)
                row = b | dict(
                    start=left, end=end, text=text[left:end], policy=strategy
                )
                if row["text"].strip():
                    rows.append(row | dict(id=digest(row)))
                if end == right:
                    break
                left = end - overlap
    return rows


def tokens(s):
    parts = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*|[\u4e00-\u9fff]+", s.lower())
    return [
        t
        for w in parts
        for t in (
            [w] if w.isascii() else list(w) + [w[i : i + 2] for i in range(len(w) - 1)]
        )
    ]


class BM25:
    def __init__(self, texts):
        self.rows = [Counter(tokens(x)) for x in texts]
        self.df = Counter(k for d in self.rows for k in d)
        self.avg = sum(d.total() for d in self.rows) / max(len(self.rows), 1)

    def score(self, q):
        n = len(self.rows)
        terms = set(tokens(q))
        return [
            sum(
                math.log1p((n - self.df[w] + 0.5) / (self.df[w] + 0.5))
                * d[w]
                * 2.5
                / (d[w] + 1.5 * (0.25 + 0.75 * d.total() / self.avg))
                for w in terms
                if d[w]
            )
            for d in self.rows
        ]


def rrf(lists, c=60):
    result = Counter()
    for order in lists:
        for rank, item in enumerate(dict.fromkeys(order), 1):
            result[item] += 1 / (c + rank)
    return result


def normalize(x):
    x = np.asarray(x, dtype="float32")
    require(x.ndim == 2 and x.shape[1] > 0 and np.isfinite(x).all(), "BAD_VECTOR")
    norm = np.linalg.norm(x, axis=1, keepdims=True)
    require((norm > 0).all() and np.isfinite(norm).all(), "ZERO_VECTOR")
    return np.ascontiguousarray(x / norm)


def exact(x, q):
    import faiss

    x, q = normalize(x), normalize(q)
    require(x.shape[1] == q.shape[1] and len(x) > 0, "DIMENSION")
    index = faiss.IndexFlatIP(x.shape[1])
    index.add(x)
    scores, ids = index.search(q, len(x))
    full = np.empty_like(scores)
    np.put_along_axis(full, ids, scores, axis=1)
    return full, ids


@lru_cache(maxsize=1)
def encoder():
    import torch
    import faiss
    from sentence_transformers import SentenceTransformer

    torch.set_num_threads(1)
    faiss.omp_set_num_threads(1)
    path = local_file(Path(os.environ["SRA_BGE"]))
    require(filehash(local_file(LOCK))=="885bd9c4e173981d9f4435317d1a12351df3be9faaf6629788bfdf2bdb936c5e","MODEL_MISMATCH")
    lock = json.loads(LOCK.read_text())
    entries=list(path.rglob("*"))
    require(not path.is_symlink() and not any(p.is_symlink() or getattr(p,"is_junction",lambda:False)() for p in entries) and {p.relative_to(path).as_posix() for p in entries if p.is_file()}==set(lock["files"]) and "model.safetensors" in lock["files"],"MODEL_MISMATCH")
    for name, row in lock["files"].items():
        require(filehash(path / name) == row["sha256"], "MODEL_MISMATCH")
    model = SentenceTransformer(
        str(path), device="cpu", local_files_only=True, trust_remote_code=False,
        model_kwargs={"use_safetensors":True}
    )
    require(model.get_embedding_dimension() == 512, "MODEL_DIM")
    return model


def embed(texts, query=False):
    return normalize(
        encoder().encode(
            [(INSTRUCTION if query else "") + t for t in texts],
            batch_size=16,
            show_progress_bar=False,
            normalize_embeddings=True,
        )
    )


def build(base=Path("artifacts/index"), strategy="structure"):
    docs, blocks = ingest()
    rows = chunk(blocks, strategy)
    x = embed([r["text"] for r in rows])
    buf = io.BytesIO()
    np.save(buf, x, allow_pickle=False)
    raw = buf.getvalue()
    spec = dict(
        files={p.name: filehash(p) for p in sorted(ROOT.iterdir())},
        embedding=filehash(LOCK),
        instruction=INSTRUCTION,
        max_len=encoder().max_seq_length,
        normalize=True,
        strategy=strategy,
        rows=digest(rows),
        dim=512,
        corpus=digest(docs),
        vectors=sha(raw),
    )
    identity = digest(spec)
    folder = local_file(base / identity)
    atomic(folder / "vectors.npy", raw)
    atomic(folder / "chunks.json", dump(rows).encode())
    atomic(folder / "manifest.json", dump(spec).encode())
    check = load(base, identity)
    require(len(check.rows) == len(rows), "INDEX_SIZE")
    atomic(base / "CURRENT", identity.encode())
    return check


def load(base=Path("artifacts/index"), identity=None):
    ident = identity or local_file(base / "CURRENT").read_text()
    require(re.fullmatch("[0-9a-f]{64}", ident), "INDEX_ID")
    folder = local_file(base / ident)
    for name in ('manifest.json','chunks.json','vectors.npy'):
        local_file(folder / name)
    for doc in local_file(ROOT).iterdir():
        local_file(doc)
    spec = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
    require(
        digest(spec) == ident
        and spec["embedding"] == filehash(LOCK)
        and spec["instruction"] == INSTRUCTION,
        "INDEX_MISMATCH",
    )
    require(
        spec["files"] == {p.name: filehash(p) for p in sorted(ROOT.iterdir())},
        "STALE_INDEX",
    )
    rows = json.loads((folder / "chunks.json").read_text(encoding="utf8"))
    require(
        digest(rows) == spec["rows"]
        and spec["vectors"] == filehash(folder / "vectors.npy"),
        "INDEX_CORRUPT",
    )
    x = np.load(folder / "vectors.npy", allow_pickle=False)
    require(x.shape == (len(rows), 512) and x.dtype==np.float32 and np.isfinite(x).all(), "DIMENSION")
    return Retriever(rows, x, ident)


def lexical():
    d = json.loads(local_file(Path("data/lexical.json")).read_text(encoding="utf8"))
    require(d["snapshot"] == digest(d["rows"]), "CORPUS_MISMATCH")
    return Retriever(d["rows"], None, d["snapshot"])


class Retriever:
    def __init__(self, rows, x, identity):
        self.rows = rows
        self.x = x
        self.snapshot = identity
        self.bm = BM25([r["text"] for r in rows])
        self.byid = {r["id"]: r for r in rows}
        require(len(self.byid) == len(rows), "DUPLICATE_ID")

    def search(
        self,
        q,
        k=5,
        method=None,
        version=None,
        remote=False,
        vector=None,
        distinct=True,
    ):
        method = (
            method
            or getattr(self, "default_method", None)
            or ("rrf" if self.x is not None else "bm25")
        )
        require(
            type(k) is int and 0 < k <= 100 and method in ("rrf", "bm25", "dense"),
            "BAD_FILTER",
        )
        require(
            version in (None, "v1", "v2") and type(q) is str and q.strip(), "BAD_FILTER"
        )
        valid = [
            i
            for i, r in enumerate(self.rows)
            if (not remote or r["remote"])
            and (
                not version
                or not r["doc"].startswith("policy")
                or version == r["version"]
            )
        ]
        if not valid:
            return []
        scores = self.bm.score(q)

        def order(s):
            return sorted(valid, key=lambda i: (-s[i], self.rows[i]["id"]))

        sparse = [i for i in order(scores) if scores[i] > 0]
        dense = {}
        fused = {}
        if method != "bm25":
            require(self.x is not None, "NO_WEIGHTS")
            v = embed([q], True) if vector is None else vector
            dense = dict(enumerate(map(float, exact(self.x, v)[0][0])))
            dense_order = order(dense)
            fused = rrf([sparse[:20], dense_order[:20]])
            ranked = (
                dense_order
                if method == "dense"
                else [i for i in order(fused) if fused[i]]
            )
        else:
            ranked = sparse
        result = []
        seen = set()
        for i in ranked:
            r = self.rows[i]
            doc = r["doc"]
            if distinct and doc in seen:
                continue
            seen.add(doc)
            overlap = set(tokens(q)) & set(tokens(r["text"]))
            supported = len(overlap) >= 2 or any(
                x.isascii() and len(x) > 2 for x in overlap
            )
            result.append(
                r
                | dict(
                    rank=len(result) + 1,
                    bm25=scores[i],
                    dense=dense.get(i),
                    rrf=fused.get(i),
                    match=supported,
                )
            )
            if len(result) == k:
                break
        return result
