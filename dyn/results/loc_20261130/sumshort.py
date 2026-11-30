import json, sys, numpy as np
for fn in sys.argv[1:]:
    rows = [json.loads(l) for l in open(fn) if l.startswith("{")]
    print("==", fn.split("/")[-1])
    for v in ("base", "drop", "r3", "r5", "r8", "hz15"):
        R = [r for r in rows if r["v"] == v]
        if not R: continue
        f = np.array([r["fused"][:2] for r in R]); L = np.array([r["legs"][:2] for r in R]); K = np.array([[x if x is not None else np.nan for x in r["kiss"]] for r in R])
        print("%-5s n=%d legs %.3f/%.2f (max %.3f/%.2f) kiss %.3f/%.2f fused %.3f/%.2f (max %.3f/%.2f) vn %.3f-%.3f step %.2f mm" % (v, len(R), L[:,0].mean(), np.abs(L[:,1]).mean(), L[:,0].max(), np.abs(L[:,1]).max(), np.nanmean(K[:,0]), np.nanmean(np.abs(K[:,1])), f[:,0].mean(), np.abs(f[:,1]).mean(), f[:,0].max(), np.abs(f[:,1]).max(), min(r["vn_ratio"] for r in R), max(r["vn_ratio"] for r in R), max(r["step"][0] for r in R)))
    print("   base per file:", [(r["f"], r["fused"][:2]) for r in rows if r["v"] == "base"])
