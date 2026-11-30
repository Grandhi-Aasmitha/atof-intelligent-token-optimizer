# Five-feature review and runtime boundaries
Run `python -m atof.review_runtime` or click **Run five-feature review** in the unified dashboard. This is a controlled offline fixture, not normal chat activation, and deliberately bypasses the global switch only for isolated diagnostic arms. Tests are not mixed with agent history.

| Feature | Test | Acceptance |
|---|---|---|
| RAG Retrieval Optimizer | Three ranked chunks, one required | Required + relevant retained, irrelevant removed; fewer estimated input tokens |
| Semantic Compression Optimizer | Repeated schema of typed factual triples | Fact values, order, duplicates and conflicts exactly reconstruct; smaller representation |
| Prompt Caching Optimizer | Two requests with identical long prefix | Observe positive cached_input_tokens from a supported provider; no claim of reduced input length |
| Response Cache Optimizer | Exact same approved task, evidence, scope, model, settings, revision | Second request makes zero model calls; TTL, quality, OFF and revision checks |
| Output Token Optimizer | 256 vs 96 max output budget | Complete answers pass required terms and observed output token count decreases |

The last four are scoped owned-runtime previews and do not make the full 22 runtime-dependent catalog executable in native chat. Typed fact compression is not arbitrary free-text semantic summarization. Output limits may cause incomplete answers; do not report those as quality-passing. The exact cache is process-local, must be used only for authorized pure stable requests, and stores only in memory; no cross-user cache.

Optional paid live public-fixture benchmark: set an approved OPENAI_API_KEY securely in the environment, then `python -m atof.review_runtime --live --model <approved-model> --confirm-paid`. This sends up to nine actual requests (two prompt-cache, one or two response-cache, two output-cap, four RAG AB/BA). The provider may not report a cache hit or may return incomplete output; the corresponding test fails rather than inventing a pass. Choose a model that supports the requested parameters. Usage observations do not prove billing savings. No Copilot subscription or normal chat usage is measured by this command. No keys, response text or source data stored in reports. Compare required-term results and manually review quality separately before claiming savings.
