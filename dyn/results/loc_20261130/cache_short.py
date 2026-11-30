"""Cache LidarFrontend results of the 7 sysid recordings x 6 variants for one window setting (3 processes, threads=1).
  python3 cache_short.py TAG '{"window":0.5}'"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
os.chdir(os.path.expanduser("~/Documents/Go2_assitant"))
tag, base = sys.argv[1], json.loads(sys.argv[2])
C = "dyn/results/loc_20261130/cache"
F = ["dyn/real_20261129/s1_fit.npz", "dyn/real_20261129/s1_test.npz"] + ["dyn/real_20261130/%s.npz" % n for n in ("s2_db", "s2_fit", "s2_test", "s3_fit", "s3_test")]
V = {"base": {}, "drop": {"dropout": [10, 15]}, "r3": {"max_range": 3.0}, "r5": {"max_range": 5.0}, "r8": {"max_range": 8.0}, "hz15": {"lidar_hz": 0}}
jobs = []
for f in F:
    for vn, vk in V.items():
        kw = dict(base); kw.update(vk); kw["fe_kw"] = {"threads": 1}
        out = "%s/%s_%s_%s.pkl" % (C, os.path.basename(f)[:-4], tag, vn)
        if not (os.path.exists(out) and os.path.getsize(out) > 0):
            jobs.append((f, out, json.dumps(kw)))
def go(j):
    with open(C + "/short.log", "a") as lg:
        subprocess.run([os.path.expanduser("~/.venvs/loc_kiss/bin/python"), "dyn/results/loc_20261130/fecache.py"] + list(j), stdout=lg, stderr=subprocess.STDOUT)
with ThreadPoolExecutor(int(os.environ.get("NPROC", "3"))) as ex:
    list(ex.map(go, jobs))
print("done", tag, len(jobs))
