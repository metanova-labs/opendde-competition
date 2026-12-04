sed -n '1,220p' /workspace/OpenDDE/runner/dumper.py
docker image inspect aurekaresearch/opendde:v2 --format '{{.Id}} {{json .Config.Env}}'
docker run --rm --entrypoint python aurekaresearch/opendde:v2 -c 'import runner,sys;print(runner.__path__); print(sys.executable)'
