# SPDX-License-Identifier: Apache-2.0
"""
Cosmos+ OpenSSD L2 adapter for LMCache (multiprocess mode), loaded as a plugin:

  lmcache server ... --l2-adapter '{"type": "plugin",
      "module_path": "cosmos_l2_adapter", "class_name": "CosmosL2Adapter",
      "adapter_params": {"device": "auto", "base_lba": 16777216, "capacity_gb": 32,
                         "index_path": "/state/cosmos_l2_index.pkl"}}'

Stage A of the OpenQUASAR integration: LMCache KV chunks are stored on the Cosmos+ board
with standard NVMe writes and loaded back with standard NVMe reads (no QUASAR selection yet).
No change to vLLM or LMCache source.

Layout: each object gets a contiguous, 16 KiB-aligned (one FTL slice) LBA extent starting at
base_lba. The key -> (lba, nbytes) index is kept in memory and persisted to index_path, so a
restarted LMCache server (empty L1) can still serve the KV from the SSD.

Safety: refuses any device whose model string does not contain "Cosmos" (same check as
quasar_host.py), and only writes inside [base_lba, base_lba + capacity).
"""

from __future__ import annotations

import asyncio
import os
import pickle
import sys
import threading
import time
from collections import defaultdict
from typing import Any, Optional

import torch  # noqa: F401  # must precede lmcache_native

from lmcache.lmcache_native import Bitmap
from lmcache.v1.common.logging import init_logger
from lmcache.v1.distributed.api import MemoryResidency, MemorySegment, MemoryTags
from lmcache.v1.distributed.internal_api import L2StoreResult
from lmcache.v1.distributed.l2_adapters.base import L2AdapterInterface, L2TaskId
from lmcache.v1.distributed.l2_adapters.config import L2AdapterConfigBase
from lmcache.v1.memory_management import MemoryObj
from lmcache.v1.platform import create_event_notifier

sys.path.insert(0, os.environ.get("QUASAR_DIR", "/quasar"))
import quasar_host as qh  # noqa: E402  (NVMe passthrough driver, Cosmos model check)

logger = init_logger(__name__)

LBA = 4096
SLICE = 16384


class CosmosL2AdapterConfig(L2AdapterConfigBase):
    def __init__(self, device: str = "auto", base_lba: int = 16 << 20, capacity_gb: float = 32.0,
                 index_path: str = "/state/cosmos_l2_index.pkl", nsid: int = 1):
        self.device = device
        self.base_lba = int(base_lba)
        self.capacity_gb = float(capacity_gb)
        self.index_path = index_path
        self.nsid = int(nsid)

    @classmethod
    def from_dict(cls, d: dict) -> "CosmosL2AdapterConfig":
        return cls(device=d.get("device", "auto"), base_lba=int(d.get("base_lba", 16 << 20)),
                   capacity_gb=float(d.get("capacity_gb", 32.0)),
                   index_path=d.get("index_path", "/state/cosmos_l2_index.pkl"),
                   nsid=int(d.get("nsid", 1)))

    @classmethod
    def help(cls) -> str:
        return ("CosmosL2Adapter fields: device ('auto' = first NVMe whose model contains 'Cosmos'), "
                "base_lba (int, multiple of 4), capacity_gb (float), index_path (str), nsid (int)")


class CosmosL2Adapter(L2AdapterInterface):
    def __init__(self, config: CosmosL2AdapterConfig | dict[str, Any], **_kwargs: object):
        if isinstance(config, dict):
            config = CosmosL2AdapterConfig.from_dict(config)
        assert config.base_lba % 4 == 0, "base_lba must be 16 KiB aligned"
        cap = int(config.capacity_gb * (1024 ** 3))
        super().__init__(max_capacity_bytes=cap)
        self._cfg = config
        dev = qh.find_cosmos(None if config.device == "auto" else config.device, False)
        self._dev = qh.Cosmos(dev, config.nsid)
        self._dev_model = qh.sysfs_model(dev)
        self._end_lba = config.base_lba + cap // LBA

        self._store_efd = create_event_notifier()
        self._lookup_efd = create_event_notifier()
        self._load_efd = create_event_notifier()

        # key -> (lba, nbytes); simple bump allocator + free list of (lba, nslices)
        self._index: dict = {}
        self._next_lba = config.base_lba
        self._free: list[tuple[int, int]] = []
        self._locked: dict = defaultdict(int)
        self.stats = {"store_objs": 0, "store_bytes": 0, "store_s": 0.0,
                      "load_objs": 0, "load_bytes": 0, "load_s": 0.0, "lookup_hits": 0, "lookup_miss": 0}
        self._load_index()

        self._next_id: L2TaskId = 0
        self._done_store: dict[L2TaskId, L2StoreResult] = {}
        self._done_lookup: dict[L2TaskId, Bitmap] = {}
        self._done_load: dict[L2TaskId, Bitmap] = {}
        self._lock = threading.Lock()
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        logger.info("[COSMOS-L2] device %s (%s), LBA [%d, %d), %.1f GiB, %d objects restored from %s",
                    dev, self._dev_model, config.base_lba, self._end_lba, config.capacity_gb,
                    len(self._index), config.index_path)

    # ---------------- index persistence
    def _load_index(self):
        try:
            with open(self._cfg.index_path, "rb") as f:
                st = pickle.load(f)
            if st.get("base_lba") == self._cfg.base_lba and st.get("device_model") == self._dev_model:
                self._index, self._next_lba, self._free = st["index"], st["next_lba"], st["free"]
        except FileNotFoundError:
            pass
        except Exception as e:  # corrupted index: start empty, never trust partial state
            logger.warning("[COSMOS-L2] could not load index (%s); starting empty", e)

    def _save_index(self):
        os.makedirs(os.path.dirname(self._cfg.index_path) or ".", exist_ok=True)
        tmp = self._cfg.index_path + ".tmp"
        with open(tmp, "wb") as f:
            pickle.dump({"base_lba": self._cfg.base_lba, "device_model": self._dev_model,
                         "index": self._index, "next_lba": self._next_lba, "free": self._free}, f)
        os.replace(tmp, self._cfg.index_path)

    # ---------------- allocation
    def _alloc(self, nbytes: int) -> Optional[int]:
        nsl = (nbytes + SLICE - 1) // SLICE
        for i, (lba, n) in enumerate(self._free):
            if n >= nsl:
                if n == nsl:
                    self._free.pop(i)
                else:
                    self._free[i] = (lba + nsl * 4, n - nsl)
                return lba
        if self._next_lba + nsl * 4 > self._end_lba:
            return None
        lba = self._next_lba
        self._next_lba += nsl * 4
        return lba

    # ---------------- event fds
    def get_store_event_fd(self) -> int:
        return self._store_efd.fileno()

    def get_lookup_and_lock_event_fd(self) -> int:
        return self._lookup_efd.fileno()

    def get_load_event_fd(self) -> int:
        return self._load_efd.fileno()

    # ---------------- store
    def submit_store_task(self, keys: list, objects: list[MemoryObj]) -> L2TaskId:
        with self._lock:
            tid = self._new_id()
        asyncio.run_coroutine_threadsafe(self._do_store(keys, objects, tid), self._loop)
        return tid

    def pop_completed_store_tasks(self) -> dict[L2TaskId, L2StoreResult]:
        with self._lock:
            done, self._done_store = self._done_store, {}
        return done

    async def _do_store(self, keys, objects, tid):
        ok, total, stored_k, stored_s = True, 0, [], []
        t0 = time.perf_counter()
        try:
            for key, obj in zip(keys, objects, strict=True):
                if key in self._index:
                    continue
                data = obj.tensor.contiguous().view(torch.uint8).numpy().tobytes()
                n = len(data)
                lba = self._alloc(n)
                if lba is None:
                    logger.warning("[COSMOS-L2] SSD region full; skipping key")
                    continue
                pad = (-n) % LBA
                try:
                    self._dev.write(lba, data + b"\0" * pad)
                except Exception:
                    self._free.append((lba, (n + SLICE - 1) // SLICE))
                    raise
                self._index[key] = (lba, n)
                total += n
                stored_k.append(key)
                stored_s.append(n)
            if stored_k:
                self._save_index()
        except Exception as e:
            ok = False
            logger.error("[COSMOS-L2] store failed: %s", e)
        dt = time.perf_counter() - t0
        self.stats["store_objs"] += len(stored_k)
        self.stats["store_bytes"] += total
        self.stats["store_s"] += dt
        if stored_k:
            logger.info("[COSMOS-L2] STORE %d obj, %.2f MiB in %.3f s (%.1f MiB/s) -> NVMe write",
                        len(stored_k), total / 2 ** 20, dt, total / 2 ** 20 / max(dt, 1e-9))
        with self._lock:
            self._done_store[tid] = L2StoreResult(ok, total)
        if stored_k:
            self._notify_keys_stored(stored_k, stored_s)
        self._store_efd.notify()

    # ---------------- lookup & lock
    def submit_lookup_and_lock_task(self, keys: list, group_layout_descs: dict) -> L2TaskId:
        with self._lock:
            tid = self._new_id()
        self._loop.call_soon_threadsafe(self._do_lookup, keys, tid)
        return tid

    def _do_lookup(self, keys, tid):
        bm = Bitmap(len(keys))
        hits = 0
        for i, k in enumerate(keys):
            if k in self._index:
                bm.set(i)
                self._locked[k] += 1
                hits += 1
        self.stats["lookup_hits"] += hits
        self.stats["lookup_miss"] += len(keys) - hits
        with self._lock:
            self._done_lookup[tid] = bm
        self._lookup_efd.notify()

    def query_lookup_and_lock_result(self, task_id: L2TaskId) -> Bitmap | None:
        with self._lock:
            return self._done_lookup.pop(task_id, None)

    def submit_unlock(self, keys: list) -> None:
        def _unlock(ks):
            for k in ks:
                if self._locked.get(k, 0) <= 1:
                    self._locked.pop(k, None)
                else:
                    self._locked[k] -= 1
        self._loop.call_soon_threadsafe(_unlock, keys)

    # ---------------- load
    def submit_load_task(self, keys: list, objects: list[MemoryObj]) -> L2TaskId:
        with self._lock:
            tid = self._new_id()
        asyncio.run_coroutine_threadsafe(self._do_load(keys, objects, tid), self._loop)
        return tid

    def query_load_result(self, task_id: L2TaskId) -> Bitmap | None:
        with self._lock:
            return self._done_load.pop(task_id, None)

    async def _do_load(self, keys, objects, tid):
        bm = Bitmap(len(keys))
        total, accessed = 0, []
        t0 = time.perf_counter()
        for i, k in enumerate(keys):
            ent = self._index.get(k)
            if ent is None:
                continue
            lba, n = ent
            try:
                raw = self._dev.read(lba, n + (-n) % LBA)[:n]
                dst = objects[i].tensor
                dst.view(torch.uint8).view(-1).copy_(torch.frombuffer(bytearray(raw), dtype=torch.uint8))
                bm.set(i)
                total += n
                accessed.append(k)
            except Exception as e:
                logger.error("[COSMOS-L2] load failed: %s", e)
        dt = time.perf_counter() - t0
        self.stats["load_objs"] += len(accessed)
        self.stats["load_bytes"] += total
        self.stats["load_s"] += dt
        if accessed:
            logger.info("[COSMOS-L2] LOAD %d obj, %.2f MiB in %.3f s (%.1f MiB/s) <- NVMe read",
                        len(accessed), total / 2 ** 20, dt, total / 2 ** 20 / max(dt, 1e-9))
            self._notify_keys_accessed(accessed)
        with self._lock:
            self._done_load[tid] = bm
        self._load_efd.notify()

    # ---------------- eviction / misc
    def delete(self, keys: list) -> None:
        dk, ds = [], []
        for k in keys:
            ent = self._index.pop(k, None)
            if ent is None:
                continue
            lba, n = ent
            self._free.append((lba, (n + SLICE - 1) // SLICE))
            dk.append(k)
            ds.append(n)
        if dk:
            self._save_index()
            self._notify_keys_deleted(dk, ds)

    def get_memory_tags(self) -> MemoryTags:
        return MemoryTags(MemorySegment.STORAGE, MemoryResidency.LOCAL)

    def report_status(self) -> dict:
        return {"is_healthy": True, "type": "CosmosL2Adapter", "device_model": self._dev_model,
                "objects": len(self._index), "next_lba": self._next_lba, **self.stats}

    def close(self) -> None:
        if self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=5)
        try:
            self._save_index()
        except Exception:
            pass
        self._dev.close()
        self._store_efd.close()
        self._lookup_efd.close()
        self._load_efd.close()

    def _run_loop(self):
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _new_id(self) -> L2TaskId:
        t = self._next_id
        self._next_id += 1
        return t
