# Third-party and original material

Original software and original documentation are licensed under MIT, Copyright (c) 2026 DylanMx. Third-party terms remain in force. Public distribution requires a separate review.

The following unmodified JOSS papers are credited to the authors and licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Physical-page text and chunks extracted by local processing may differ in layout. See data/corpus_manifest.json for SHA-256 and ingestion diagnostics.

- David Zwicker, [py-pde: A Python package for solving partial differential equations](https://doi.org/10.21105/joss.02158).
- Tom Gustafsson and G. D. McBain, [scikit-fem: A Python package for finite element assembly](https://doi.org/10.21105/joss.02369).
- Nathan Bell, Luke N. Olson, Jacob Schroder and Ben Southworth, [PyAMG: Algebraic Multigrid Solvers in Python](https://doi.org/10.21105/joss.05495).

The 13 Markdown notes and 300 synthetic records were created for this project with AI assistance. Four Poisson records were measured separately. No unpublished research inputs were ingested. A BGE cache was used locally for numerical experiments. No model files ship with the project. The [BAAI model card](https://huggingface.co/BAAI/bge-small-zh-v1.5) identifies the license as MIT. Pin and file digests are in configs/bge.lock.json.

Runtime dependencies are installed separately under their upstream terms. These include Pydantic, HTTPX, LangGraph and the SQLite checkpointer, NumPy, SciPy, PyTorch, Sentence Transformers, Transformers, FAISS, pypdf and Matplotlib. No third-party wheels or fonts are redistributed in the source candidate. The application was written separately from the prerequisite labs. Prior dependency versions, a permitted local model cache and regression concepts informed the implementation. No prior lab package is needed at runtime.

Distribution review, 2026-12-13. The paper records [2158](https://joss.theoj.org/papers/10.21105/joss.02158), [2369](https://joss.theoj.org/papers/10.21105/joss.02369) and [5495](https://joss.theoj.org/papers/10.21105/joss.05495) and embedded attribution statements were checked. Keep attribution, original DOI and license link with these files. Their article licenses do not grant rights to reuse the associated software under the same terms. The configuration records the BGE revision only.
