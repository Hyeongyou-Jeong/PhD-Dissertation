FROM vllm/vllm-openai-cpu:latest-x86_64
ENV PIP_INDEX_URL=https://pypi.org/simple
RUN pip freeze > /tmp/base-constraints.txt && \
    pip install --no-deps "lmcache==0.5.9" && \
    pip install -c /tmp/base-constraints.txt aiofile aiofiles awscrt nvtx "opentelemetry-exporter-prometheus>=0.50b0,<=0.61b0" pytest "grpcio-observability==1.78.0" redis "setuptools_scm>=8" sortedcontainers google-cloud-bigtable
