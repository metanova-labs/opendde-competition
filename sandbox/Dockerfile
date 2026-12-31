# syntax=docker/dockerfile:1.7
# Competitor execution sandbox for NOVA OpenDDE (urdof7/opendde-sandbox)
# Built on top of the pinned upstream OpenDDE v2 runtime so competitors have the
# full stock model, PyTorch, Triton, RDKit, plus C++/CUDA JIT tooling (g++, nvcc, ninja, cmake)
# inside --network none containers.
FROM aurekaresearch/opendde@sha256:3d283d2cbbef944fe4c428a3ab43f980a5cad03b5cdffcd359c39bdbbfeaafcc

USER root

RUN sed -i 's|mirror\.kakao\.com|archive.ubuntu.com|g' /etc/apt/sources.list /etc/apt/sources.list.d/*.list /etc/apt/sources.list.d/*.sources 2>/dev/null || true \
    && apt-get update \
    && apt-get install -y --no-install-recommends build-essential cmake ninja-build \
    && rm -rf /var/lib/apt/lists/*

COPY sandbox/requirements.txt /tmp/sandbox-requirements.txt
RUN umask 0022 \
    && CUDA_MM="$(/opt/python/current/bin/python -c 'import torch; print(torch.version.cuda or "")')" \
    && case "${CUDA_MM}" in \
        13.*) CUDA_PKGS="nvidia-cuda-nvcc==${CUDA_MM}.* nvidia-nvvm==${CUDA_MM}.* nvidia-cuda-crt==${CUDA_MM}.* nvidia-cuda-runtime==${CUDA_MM}.* nvidia-cuda-cccl==${CUDA_MM}.*" ;; \
        12.*) CUDA_PKGS="nvidia-cuda-nvcc-cu12==${CUDA_MM}.* nvidia-cuda-runtime-cu12==${CUDA_MM}.* nvidia-cuda-cccl-cu12==${CUDA_MM}.*" ;; \
        *)    CUDA_PKGS="nvidia-cuda-nvcc nvidia-cuda-runtime nvidia-cuda-cccl" ;; \
       esac \
    && /opt/python/current/bin/python -m pip install \
        --break-system-packages \
        --no-cache-dir \
        --upgrade-strategy only-if-needed \
        -r /tmp/sandbox-requirements.txt \
        ${CUDA_PKGS} \
    && rm -f /tmp/sandbox-requirements.txt

# Expose pip-installed NVIDIA CUDA Toolkit (nvcc + headers) as /opt/cuda so PyTorch
# cpp_extension, torch.compile Inductor, and opendde_kernel find nvcc automatically.
RUN /opt/python/current/bin/python - <<'PY'
import os, site
from pathlib import Path

cuda_root = Path("/opt/cuda")
for sub in ("bin", "include", "lib64", "nvvm"):
    (cuda_root / sub).mkdir(parents=True, exist_ok=True)

for sp in site.getsitepackages():
    nv = Path(sp) / "nvidia"
    if not nv.is_dir():
        continue
    for pkg in sorted(nv.iterdir()):
        for src_sub, dst_sub in (("bin", "bin"), ("include", "include"), ("lib", "lib64"), ("nvvm", "nvvm")):
            src = pkg / src_sub
            if not src.is_dir():
                continue
            for item in src.iterdir():
                target = cuda_root / dst_sub / item.name
                if not target.exists():
                    os.symlink(item, target)
PY

# Create non-root miner user matching DockerRunner (--user=10001:10001)
RUN (getent group 10001 || groupadd -g 10001 mineruser) \
    && (id -u 10001 >/dev/null 2>&1 || useradd -u 10001 -g 10001 -M -s /usr/sbin/nologin mineruser) \
    && chmod -R a+rX /opt/cuda

ENV CUDA_HOME=/opt/cuda \
    PATH=/opt/cuda/bin:/opt/python/current/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    LD_LIBRARY_PATH=/opt/cuda/lib64 \
    OPENDDE_ROOT_DIR=/assets/opendde \
    HOME=/tmp \
    XDG_CACHE_HOME=/tmp/cache \
    TORCHINDUCTOR_CACHE_DIR=/tmp/inductor \
    TRITON_CACHE_DIR=/tmp/triton \
    OPEN_DDE_KERNEL_CACHE_DIR=/tmp/opendde-kernel \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

USER 10001:10001

# Build-time smoke check as UID 10001: verify nvcc, C++ toolchain, CUDA headers, and Python stack.
RUN nvcc --version \
    && g++ --version \
    && cmake --version \
    && ninja --version \
    && test -f /opt/cuda/include/cuda_runtime.h \
    && printf '__global__ void k(){}\n' > /tmp/smoke.cu \
    && nvcc -arch=sm_80 -c /tmp/smoke.cu -o /tmp/smoke.o \
    && rm -f /tmp/smoke.cu /tmp/smoke.o \
    && /opt/python/current/bin/python -c "import torch, triton, einops, opendde, rdkit; print('sandbox ok:', torch.__version__, 'cuda', torch.version.cuda)"
