#!/bin/bash
# B': stage A baseline stack (vLLM CPU + LMCache MP server + CosmosL2Adapter) with QUASAR as a connector subclass.
#   ./stack_bp.sh up | down | restart | logs [N] | status
# Diff vs lmcache_cosmos/stack.sh (baseline):
#   kv_connector LMCacheMPConnector -> QuasarMPConnector (module quasar_mp_connector, subclass of it)
#   vLLM container: + /dev/nvme0n1, SYS_ADMIN, /quasar + /state mounts (in-SSD CaKV commands from the worker)
#   vLLM flags:     + --block-size 64 (one block = one 16 KiB page per head)
#                   + --max-num-batched-tokens 8192 --max-num-seqs 1 (prototype: one request, one prefill step)
#   image 0.4 = 0.3 + host/lmcache_patches (L1-only lookup hint for route="auto"); IMG=...:0.3 restores runs #1-60
set -e
IMG=${IMG:-quasar/vllm-lmcache-cpu:0.4}
MODEL=${MODEL:-Qwen/Qwen3-0.6B}
STATE=$HOME/lmc_state
L2='{"type":"plugin","module_path":"cosmos_l2_adapter","class_name":"CosmosL2Adapter","adapter_params":{"device":"auto","base_lba":16777216,"capacity_gb":32,"index_path":"/state/cosmos_l2_index.pkl"}}'
KVCFG='{"kv_connector":"QuasarMPConnector","kv_role":"kv_both","kv_connector_module_path":"quasar_mp_connector","kv_connector_extra_config":{"lmcache.mp.host":"grpc://localhost","lmcache.mp.port":5555,"lmcache.mp.mp_transfer_mode":"engine_driven","lmcache.mp.use_vmm_api":false}}'
COMMON="--network host --ipc host --security-opt seccomp=unconfined -e OPENBLAS_NUM_THREADS=1"
NVME="--cap-add SYS_ADMIN --device /dev/nvme0n1:/dev/nvme0n1 -v $HOME/quasar:/quasar -v $STATE:/state -e QUASAR_DIR=/quasar"

up() {
  mkdir -p "$STATE"
  sudo docker run -d --name lmc-server $COMMON $NVME -e PYTHONPATH=/quasar/lmcache_cosmos \
    --entrypoint lmcache $IMG server --l1-size-gb ${L1_GB:-2} --eviction-policy LRU --supported-transfer-mode engine_driven --port 5555 --chunk-size ${LMC_CHUNK:-256} --l2-adapter "$L2" >/dev/null
  for i in $(seq 1 30); do sudo docker logs lmc-server 2>&1 | grep -q "COSMOS-L2\] device" && break; sleep 2; done
  sudo docker logs lmc-server 2>&1 | grep -E "COSMOS-L2|rror" | sed 's/\x1b\[[0-9;]*m//g' | tail -3
  sudo docker run -d --name vllm $COMMON $NVME -e PYTHONPATH=/quasar/bprime -v $HOME/hf_cache:/root/.cache/huggingface -e VLLM_CPU_KVCACHE_SPACE=4 \
    --entrypoint vllm $IMG serve "$MODEL" --dtype bfloat16 --max-model-len ${MAX_LEN:-4096} --port 8000 --enforce-eager \
    --disable-hybrid-kv-cache-manager --no-enable-prefix-caching --kv-transfer-config "$KVCFG" \
    --block-size 64 --max-num-batched-tokens 8192 --max-num-seqs 1 >/dev/null
  for i in $(seq 1 60); do
    curl -s localhost:8000/v1/models >/dev/null 2>&1 && { echo "vLLM READY after $((i*5))s"; sudo docker logs vllm 2>&1 | grep "QUASAR-B'" | tail -4; return; }
    sudo docker ps -q -f name=^vllm$ | grep -q . || { echo "vLLM EXITED"; sudo docker logs vllm 2>&1 | grep -v OpenBLAS | tail -40; return 1; }
    sleep 5
  done
  echo "vLLM not ready"; return 1
}
down() { sudo docker rm -f vllm lmc-server >/dev/null 2>&1 || true; }
case "$1" in
  up) up ;;
  down) down ;;
  restart) down; up ;;
  logs) sudo docker logs lmc-server 2>&1 | grep -v OpenBLAS | sed 's/\x1b\[[0-9;]*m//g' | grep -E "COSMOS-L2|rror" | tail -${2:-10}
        echo ----- vllm; sudo docker logs vllm 2>&1 | grep -v OpenBLAS | grep -E "QUASAR-B'|rror|Traceback|external|hit rate" | tail -${2:-30} ;;
  status) sudo docker ps --format '{{.Names}} {{.Status}}' ;;
  *) echo "usage: $0 up|down|restart|logs|status"; exit 1 ;;
esac
