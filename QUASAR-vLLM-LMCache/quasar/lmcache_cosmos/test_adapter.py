"""Standalone test of CosmosL2Adapter against the real Cosmos+ board (run inside the LMCache container).

store -> lookup -> load -> byte compare; then close, re-open (new process state) and check the
index restores and the data still loads from the SSD.
"""
import os
import select
import sys
import time
import types

import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lmcache.v1.distributed.api import ObjectKey  # noqa: E402
from cosmos_l2_adapter import CosmosL2Adapter  # noqa: E402

PARAMS = {"device": "auto", "base_lba": 16 << 20, "capacity_gb": 4,
          "index_path": "/state/test_cosmos_l2_index.pkl"}


def wait(fd, timeout=60):
    r, _, _ = select.select([fd], [], [], timeout)
    assert r, "timeout waiting for event fd"
    os.read(fd, 8)


def obj(t):
    return types.SimpleNamespace(tensor=t)


if os.path.exists(PARAMS["index_path"]):
    os.remove(PARAMS["index_path"])

torch.manual_seed(0)
keys = [ObjectKey(chunk_hash=bytes([i]) * 32, model_name="test", kv_rank=0) for i in range(3)]
data = [torch.randn(28, 2, 256, 8 * 128).to(torch.bfloat16) for _ in range(2)] + [torch.randn(1000).to(torch.bfloat16)]

a = CosmosL2Adapter(PARAMS)
tid = a.submit_store_task(keys, [obj(d) for d in data])
wait(a.get_store_event_fd())
res = a.pop_completed_store_tasks()[tid]
print("store:", res)

tid = a.submit_lookup_and_lock_task(keys + [ObjectKey(chunk_hash=b"x" * 32, model_name="test", kv_rank=0)], {})
wait(a.get_lookup_and_lock_event_fd())
bm = a.query_lookup_and_lock_result(tid)
for m in ("test", "get", "is_set"):
    if hasattr(bm, m):
        print("lookup bitmap:", [bool(getattr(bm, m)(i)) for i in range(4)])
        break
else:
    print("lookup bitmap:", bm, [x for x in dir(bm) if not x.startswith("_")])
a.submit_unlock(keys)

outs = [torch.empty_like(d) for d in data]
t0 = time.perf_counter()
tid = a.submit_load_task(keys, [obj(o) for o in outs])
wait(a.get_load_event_fd())
a.query_load_result(tid)
same1 = [torch.equal(o.view(torch.int16), d.view(torch.int16)) for o, d in zip(outs, data)]
print("load #1 equal:", same1, "%.3f s" % (time.perf_counter() - t0))
print("status:", a.report_status())
a.close()

b = CosmosL2Adapter(PARAMS)      # restart: index from file, data from SSD
outs = [torch.empty_like(d) for d in data]
tid = b.submit_load_task(keys, [obj(o) for o in outs])
wait(b.get_load_event_fd())
b.query_load_result(tid)
same2 = [torch.equal(o.view(torch.int16), d.view(torch.int16)) for o, d in zip(outs, data)]
print("load #2 after restart equal:", same2)
b.close()
os.remove(PARAMS["index_path"])
print("ADAPTER TEST:", "PASS" if all(same1) and all(same2) else "FAIL")
