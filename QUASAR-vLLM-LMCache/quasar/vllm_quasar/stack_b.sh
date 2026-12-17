#!/bin/bash
# Stage B: vLLM (CPU, Qwen3-0.6B) + OpenQUASAR plugin (in-SSD CaKV on Cosmos+). No LMCache in this path:
# the plugin owns the prefix KV on the SSD (capture turn) and per-layer selection (QUASAR turn).
#   ./stack_b.sh up | down | logs [N] | status
# --max-num-batched-tokens 8192 : whole prompt prefilled in one forward pass (plugin requirement)
# --no-enable-prefix-caching    : every request prefills all its tokens (token count used as a request tag)
set -e
IMG=quasar/vllm-lmcache-cpu:0.3
MODEL=${MODEL:-Qwen/Qwen3-0.6B}
STATE=$HOME/lmc_state
COMMON="--network host --ipc host --security-opt seccomp=unconfined -e OPENBLAS_NUM_THREADS=1"

up() {
  mkdir -p "$STATE"
  sudo docker run -d --name vllm-b $COMMON --cap-add SYS_ADMIN --device /dev/nvme0n1:/dev/nvme0n1 \
    -v $HOME/quasar:/quasar -v "$STATE":/state -v $HOME/hf_cache:/root/.cache/huggingface \
    -e QUASAR_DIR=/quasar -e VLLM_CPU_KVCACHE_SPACE=4 -e VLLM_PLUGINS=quasar \
    --entrypoint bash $IMG -c "cp -r /quasar/vllm_quasar /tmp/vq && (pip install -q --no-deps --no-build-isolation /tmp/vq || uv pip install --system --no-deps /tmp/vq) && \
      exec vllm serve $MODEL --dtype bfloat16 --max-model-len 4096 --max-num-batched-tokens 8192 --port 8000 \
      --enforce-eager --no-enable-prefix-caching --max-num-seqs 1" >/dev/null
  for i in $(seq 1 60); do
    curl -s localhost:8000/v1/models >/dev/null 2>&1 && { echo "vLLM READY after $((i*5))s"; sudo docker logs vllm-b 2>&1 | grep "\[QUASAR\]" | tail -5; return; }
    sudo docker ps -q -f name=^vllm-b$ | grep -q . || { echo "vLLM EXITED"; sudo docker logs vllm-b 2>&1 | grep -v OpenBLAS | tail -30; return 1; }
    sleep 5
  done
  echo "vLLM not ready"; return 1
}
down() { sudo docker rm -f vllm-b >/dev/null 2>&1 || true; }
case "$1" in
  up) up ;;
  down) down ;;
  restart) down; up ;;
  logs) sudo docker logs vllm-b 2>&1 | grep -v OpenBLAS | grep -E "QUASAR|rror|Traceback" | tail -${2:-30} ;;
  status) sudo docker ps --format '{{.Names}} {{.Status}}' ;;
  *) echo "usage: $0 up|down|restart|logs|status"; exit 1 ;;
esac
