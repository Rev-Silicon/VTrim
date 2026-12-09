cd /mnt/c/RevSilicon/VTrim-diag
export PYTHONPATH=/mnt/c/RevSilicon/VTrim-diag/src OPENBLAS_NUM_THREADS=1
~/vtrim/.venv/bin/python tcad/devsim/wall3d_diag.py --task d1 --only step0_dielectric_F1xs_h1.0 --workdir /tmp/dg --json /tmp/d1_smoke.json > /tmp/d1_smoke.log 2>&1
echo exit $?
