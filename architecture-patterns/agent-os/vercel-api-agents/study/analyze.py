import json,glob,os,collections,statistics as st
P={"claude-fable-5-1":(10,50),"claude-fable-5-2":(8,40),"claude-opus-5-5":(4,20),"claude-sonnet-5-5":(2,10),"claude-sonnet-5":(2,10),"claude-haiku-5-5":(0.1,0.5)}
def cost(r):
    c=0
    for s in r.get("steps",[]):
        if not s.get("served_model"): continue
        p=P.get(s["served_model"]); 
        if not p: return None
        c+=(s["input_tokens"]*p[0]+s["output_tokens"]*p[1])/1e6
    return c
rows=collections.defaultdict(list)
for f in sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)),"results","runs","*.json"))):
    d=json.load(open(f))
    if "skipped" in d or "error" in d or d.get("_meta",{}).get("model")=="claude-fable-5-2": 
        if "error" in d: print("ERR",f,d["error"][:100])
        continue
    m=d["_meta"]; dr,ag=d["direct"],d["agentos"]
    rows[(m["model"],m["task"])].append(dict(
        cd=cost(dr),ca=cost(ag),md=sorted({s.get("served_model") for s in dr["steps"] if s.get("served_model")}),
        ma=sorted({s.get("served_model") for s in ag["steps"] if s.get("served_model")}),
        sd=dr["totals"]["ms"]/1000,sa=ag["totals"]["ms"]/1000,
        ad=len(dr.get("actions_taken",[])),aa=len(ag.get("actions_taken",[])),
        refused=[s.get("error",{}).get("reason") if isinstance(s.get("error"),dict) else s.get("error") for s in ag["steps"] if s.get("status")],
        reasons=sorted({s.get("hero",{}).get("x-hero-reason","")[:70] for s in ag["steps"]})))
tot_d=tot_a=0
print("| Model asked | Job | Runs | Direct cost (avg) | Via Agent OS (avg) | Saving | Model used via Agent OS | Actions direct/AgentOS | Time direct/AgentOS (avg s) |")
print("|---|---|---|---|---|---|---|---|---|")
for k,v in rows.items():
    cd=[x["cd"] for x in v]; ca=[x["ca"] for x in v if x["ca"] is not None]
    tot_d+=sum(cd); tot_a+=sum(ca)
    sv=(1-sum(ca)/sum(cd))*100 if ca and sum(cd) else None
    print(f"| {k[0]} | {k[1]} | {len(v)} | ${st.mean(cd):.4f} | {('$%.4f'%st.mean(ca)) if ca else 'refused'} | {('%.0f%%'%sv) if sv is not None else '-'} | {', '.join(sorted({m for x in v for m in x['ma']})) or '-'} | {sum(x['ad'] for x in v)}/{sum(x['aa'] for x in v)} | {st.mean(x['sd'] for x in v):.1f}/{st.mean(x['sa'] for x in v):.1f} |")
print(f"\nTOTAL direct ${tot_d:.3f}  via Agent OS ${tot_a:.3f}  saving {(1-tot_a/tot_d)*100:.0f}%  spent ~${tot_d+tot_a:.2f}")
for k,v in rows.items():
    print(k, "refusals:", {r for x in v for r in x["refused"] if r}, "reasons:", {r for x in v for r in x["reasons"]})
