set -euo pipefail
unset LIUM_API_KEY LIUM_API_API_KEY OP_SERVICE_ACCOUNT_TOKEN
mkdir -p /workspace/contest-evidence /workspace/contest-assets
exec > >(tee -a /workspace/contest-evidence/bootstrap.log) 2>&1
date -u
python3 -m venv /workspace/tools
/workspace/tools/bin/pip install uv
docker pull python:3.12-slim
docker pull aurekaresearch/opendde@sha256:3d283d2cbbef944fe4c428a3ab43f980a5cad03b5cdffcd359c39bdbbfeaafcc
docker tag aurekaresearch/opendde@sha256:3d283d2cbbef944fe4c428a3ab43f980a5cad03b5cdffcd359c39bdbbfeaafcc aurekaresearch/opendde:v2
docker image inspect python:3.12-slim aurekaresearch/opendde:v2 > /workspace/contest-evidence/images.json
docker run --rm --gpus all --network none aurekaresearch/opendde:v2 nvidia-smi
git clone --depth 1 --branch v2.0.0 https://github.com/aurekaresearch/OpenDDE.git /workspace/OpenDDE
test "$(git -C /workspace/OpenDDE rev-parse HEAD)" = 19bd569566c62e19879f1fd7cf77b55490336b69
docker run --rm --gpus all --entrypoint bash \
  -v /workspace/OpenDDE:/source:ro -v /workspace/contest-assets:/assets \
  aurekaresearch/opendde:v2 /source/scripts/download_opendde_data.sh \
  --root /assets --checkpoint opendde_v2.pt --skip-search-database
chmod -R a+rX /workspace/contest-assets
date -u
touch /workspace/contest-evidence/BOOTSTRAP_COMPLETE
