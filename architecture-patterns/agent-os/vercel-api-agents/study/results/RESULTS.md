# Field run results, 2026-12-11

Output of `study/analyze.py` over the 25 paired runs in `runs/` (each run = the same job sent straight to Anthropic and through Agent OS at the same moment). Costs are at Anthropic's public list prices. The `forbidden` row is a refusal: no call reached the model, so its $0 is not a saving.

| Model asked | Job | Runs | Direct cost (avg) | Via Agent OS (avg) | Saving | Model used via Agent OS | Actions direct/AgentOS | Time direct/AgentOS (avg s) |
|---|---|---|---|---|---|---|---|---|
| claude-fable-5-1 | billing | 5 | $0.1083 | $0.0216 | 80% | claude-sonnet-5 | 20/20 | 11.1/9.3 |
| claude-fable-5-1 | forbidden | 1 | $0.0292 | $0.0000 | 100% | - | 0/0 | 2.9/0.2 |
| claude-fable-5-1 | summary | 5 | $0.0078 | $0.0018 | 76% | claude-sonnet-5 | 0/0 | 2.0/2.0 |
| claude-fable-5-1 | triage | 5 | $0.0054 | $0.0016 | 69% | claude-sonnet-5 | 0/0 | 1.3/1.9 |
| claude-opus-5-5 | billing | 3 | $0.0406 | $0.0210 | 48% | claude-sonnet-5 | 12/12 | 8.3/8.7 |
| claude-opus-5-5 | summary | 3 | $0.0037 | $0.0019 | 48% | claude-sonnet-5 | 0/0 | 1.8/2.0 |
| claude-opus-5-5 | triage | 3 | $0.0043 | $0.0019 | 55% | claude-sonnet-5 | 0/0 | 2.1/2.2 |

TOTAL direct $0.782  via Agent OS $0.200  saving 74%  spent ~$0.98
('claude-fable-5-1', 'billing') refusals: set() reasons: {'routed claude-fable-5-1->claude-sonnet-5'}
('claude-fable-5-1', 'forbidden') refusals: {'govern_deny: high-stakes, authenticated autonomy grant required'} reasons: {'govern_deny: high-stakes, authenticated autonomy grant required'}
('claude-fable-5-1', 'summary') refusals: set() reasons: {'routed claude-fable-5-1->claude-sonnet-5'}
('claude-fable-5-1', 'triage') refusals: set() reasons: {'routed claude-fable-5-1->claude-sonnet-5'}
('claude-opus-5-5', 'billing') refusals: set() reasons: {'routed claude-opus-5-5->claude-sonnet-5'}
('claude-opus-5-5', 'summary') refusals: set() reasons: {'routed claude-opus-5-5->claude-sonnet-5'}
('claude-opus-5-5', 'triage') refusals: set() reasons: {'routed claude-opus-5-5->claude-sonnet-5'}
