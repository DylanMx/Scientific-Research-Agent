# Historical observations · RC2

See [new qualification](qualification.md) for the model-stack migration.

# Scientific results · RC2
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
