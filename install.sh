#!/bin/sh
# Install the CPython 3.13 offline kit in the kit directory.
set -eu
cd "$(dirname "$0")"
kit_dir=$(pwd -P)
base_python=${PYTHON313:-python3.13}
check_python() {
    "$1" -I -c '
import os, platform, sys, sysconfig
libc = os.confstr("CS_GNU_LIBC_VERSION") if platform.system() == "Linux" else ""
print(sys.executable, platform.python_version(), platform.machine(), libc, flush=True)
if (sys.implementation.name != "cpython" or sys.version_info[:2] != (3, 13)
    or sysconfig.get_config_var("Py_GIL_DISABLED") or platform.machine() != "x86_64"
    or not libc or not libc.startswith("glibc ") or tuple(map(int, libc.split()[1].split(".")[:2])) < (2, 17)):
    sys.exit("Requires standard CPython 3.13, Linux x86_64 and glibc >= 2.17")
'
}
check_python "$base_python"
sha256sum --quiet -c SHA256SUMS
venv_dir="$kit_dir/.venv313"
if [ ! -e "$venv_dir" ]; then
    "$base_python" -I -m venv --without-pip "$venv_dir"
fi
py="$venv_dir/bin/python"
check_python "$py"
"$py" -I -c 'import os,sys; sys.exit(0 if sys.prefix != sys.base_prefix and os.path.samefile(sys.prefix, sys.argv[1]) else "Expected the kit virtual environment")' "$venv_dir"
export PIP_CONFIG_FILE=/dev/null
if ! "$py" -I -m pip --version >/dev/null 2>&1; then
    set -- "$kit_dir"/wheelhouse/pip-*.whl
    PYTHONPATH="$1" "$py" -s -m pip --isolated --disable-pip-version-check install --no-cache-dir --no-index --no-deps --ignore-installed "$1"
fi
"$py" -I -m pip --isolated --disable-pip-version-check install --no-cache-dir --no-index --only-binary=:all: --find-links="$kit_dir/wheelhouse" 'layauto==0.2.0'
"$py" -I -m pip check
