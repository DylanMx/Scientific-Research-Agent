# Evaluation Results & Historical Evidence

Read [the cross-study table](portfolio/evaluation.md) first for V, stopped tasks and the original targets. The studies below retain their own builds, planned denominators and review status.

## U · First-run results after review

One project owner adjudicated all 123 units with AI grading suggestions. This internally preregistered comparison used a shared author and corpus. No replacement runs. The methods have different access to tools and context. Only aggregates are public.

| Method | Automatic | Strict | Wilson 95% for strict results |
|---|---:|---:|---:|
| Manual | 4/16 | 4/16 | 10.18%–49.50% |
| LangGraph | 4/16 | 4/16 | 10.18%–49.50% |
| LLM only | 3/8 | 1/8 | 2.24%–47.09% |
| Standard RAG | 3/8 | 2/8 | 7.15%–59.07% |

The main methods passed the same four of eight QA tasks and zero of eight business tasks. There were no discordances or missing pairs. Among the controls one task passed both, one passed only standard RAG and six passed neither. The exploratory exact McNemar p-value was 1. No framework advantage can be inferred.

Each main method delivered 15/15 directly supported positive claims, covered 12/31 required facets and had 0/1 acceptable abstentions. Only seven distinct positive answers provided claims, below the required 12 tasks and 20 units per method. These descriptive rates cannot certify the semantic targets. The no-tool control had 1/7 correct complete positive answers. Standard RAG had 4/6 supported claims and 8/14 facets. Both controls earned 1/1 reasonable refusals on content but failed the exact abstention protocol.

The Graph requirement was at least 13/16. Extra cited anchors failed the locked exact-match criterion on two tasks. One answer omitted required evidence and one failed to abstain. Seven valid first proposals conflicted with local interpretation and one omitted a required filter constraint. These business failures came before tool execution. The retrieval diagnostic found all 14 required document positions across seven queries. Missing answers retain their facet denominators.

The 48 method tasks used 80 settled calls and 97,206 tokens. The estimated peak-rate cost was CNY 0.11781008. No new unresolved charges. Run python tools/fq_summary.py for the public arithmetic. No private labels, prompts or signature files are needed.

### Separate historical measurements


A targeted regression on three nearby prompts passed 3/3 automatic checks in each method. On the earlier T sample, approved refusal handling and owner review gave 11/16 Manual and 12/16 Graph, with 24/24 Graph claims directly supported and 22/28 required facets. The reviewer considered AI suggestions. All results retain separate builds, denominators and scope.


---

## RC4 · diagnostic and point-estimate studies

One owner reviewed the outputs of a single internal run. Neither task authorship nor review was externally blinded. Run python tools/rc4_summary.py to reproduce the aggregate arithmetic. The public distribution excludes individual study questions, predictions, ratings and signatures.

| Scope | Result | Wilson 95% interval |
|---|---:|---:|
| Structured RRF document Recall@5, earlier unchanged index | 18/20 | 69.90–97.21% |
| Delivered claims with direct support and acceptable scientific and unit checks | 22/22 | 85.13–100% |
| Required facets actually covered | 20/23 | 67.87–95.46% |
| Correct refusals | 2/2 | 34.24–100% |
| Graph task success across the entire planned set | 13/16 | 56.99–93.41% |

All 16 Graph tasks were observed. Twelve produced 22 assessable claims. Missing claims do not earn coverage. One answer omitted a required condition. An owner correction reduced coverage from 21/23 to 20/23 without changing the failed task. Two other tasks failed parsing. The four study thresholds (85%, 90%, 85%, 80%) are met at the point estimate only. Multiple units can come from one task. Intervals do not adjust for that dependence.

The separate, previously seen diagnostic had 11/12 automatic and 10/12 strict passes. Manual passed 5/5 and Graph 4/5 after one partial-support judgment. The single-turn controls scored 1/1 without retrieval and 0/1 with retrieval because the refusal included a citation. These selected cases cannot establish superiority.

RC3 automatic manual and Graph results were 12/16 and 11/16, with 11/14 each in observed pairs. The initial RC4 studies used 95 settled requests and 144,250 tokens. Three earlier unresolved provider replies remain separately reserved. No additional paid inference was used for the owner review.

## RC2 · historical observations

See [new qualification](qualification.md) for the model-stack migration.

### Scientific results
Every row below is from this machine. Status and semantic correctness have separate denominators. The offline tables predate the protocol repair. Read the [separate live results](live_validation.md) for the four provider-backed jobs and two report failures.

|Question|Observation|Limit|
|---|---|---|
|Which ranking retrieves the source?|Structured BM25 19/20, Dense 20/20, RRF 18/20 at five documents. Structured RRF top-five passages cover 24/28 required anchors.|20 positive internal questions plus four negatives. Each positive here has one relevant document.|
|Which passages were actually delivered?|R0 legacy rules 17/28, R1 single query 24/28, R2 bounded context 28/28, R3 explicit partial 28/28. R3 rejected 4/4 negatives.|R2 and R3 tie on this set. The method and examples were designed by one author. These are automatic position and condition matches.|
|Does it transfer to the old diagnostic set?|RC1 7/25, RC2 12/25, complete positives 4/20 to 8/20.|This large gap limits generalization. The historical set was already observed.|
|What works without a provider?|24/24 scripted manual, graph and HTTP tasks on the new internal holdout. Earlier validation 15/16 per method. Mock paired H08 failed final-answer validation in both paths.|No RC2 model accuracy or human support rate. No inference of an intelligence difference.|
|Does the service recover?|Three test processes, one task, 42 graph checkpoints, six simulated sends, one approved operation and one report.|Simulated responses and a test vote. A real human decision is still required on a separately authorized live run.|
|Does concurrency improve the tail?|75/75 succeeded over five groups per level. At concurrency 1 and 8, p95 end-to-end was 1.388 s and 11.891 s.|Loopback, scripted, one supervisor. Contention and concurrent local work affect throughput.|

The new [aggregate observations](../evaluation/public/README.md) can be checked without private gold labels. The historical aggregate files remain separate. The four-grid Poisson study uses a manufactured sine solution, the negative Laplacian, a five-point stencil and homogeneous Dirichlet data. With h=1/(N+1), the last local order is about 2.000130. Check the error against the exact solution, independently of the linear residual. Reproduction timings vary.

![An approved local numerical report](figures/report.png)

## RC4 C · additional alternating comparison on the RC4 build

This internal set uses new wording and overlapping source material. Each method ran independently. Order alternated by task. The first eight questions also ran without tools and with standard retrieval. The original 16 pairs had two missing observations. One observed partner passed and the other failed. Those observations count toward the method rates but fall outside the 14 complete pairs. Each missing cell received one separately authorized new run. Both incomplete runs remain counted in usage and in the original denominators.

| Automatic screen | First, planned | First, observed | Including supplements | Wilson 95% including supplements |
|---|---:|---:|---:|---:|
| Manual | 8/16 | 8/15 | 8/16 | 28.00–72.00% |
| Graph | 9/16 | 9/15 | 10/16 | 38.64–81.52% |
| No tools | 2/8 | 2/8 | 2/8 | 7.15–59.07% |
| Standard retrieval | 2/8 | 2/8 | 2/8 | 7.15–59.07% |

Eight pairs cleared both automatic screens, two cleared Graph alone, six cleared neither. Four Graph responses missed required evidence, one failed task matching and one failed task binding. Either validated citation may lead a multi-aspect answer. The set of required sources is still checked. Evidence in the retrieval pool alone does not count.

The 80% strict Graph target requires 13 passes. Human review can reject automatic passes and cannot rescue failures. This set therefore misses that target. The earlier 13/16 remains a separate result. Human decisions and strict paired inference are pending. Shared authorship, order, interruptions and the small sample limit comparisons. The additional study used 128 possible sends, with 126 observed usage records totaling 165,687 tokens and two outstanding reservations. No inference about the actual provider invoice follows from these counts.
