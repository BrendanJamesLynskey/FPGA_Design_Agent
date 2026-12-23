#!/usr/bin/env bash
# Install libm2k for the ADALM2000 under the user's home, without root (brief 365). Ubuntu 24.04 amd64, CPython 3.12.
# libm2k: Analog Devices' own release (LGPL-2.1). libiio (LGPL-2.1), glog and gflags (BSD-3-Clause): the Ubuntu archive.
# Python packages: PyPI, pinned by hash (m2k_requirements.txt). Nothing is written outside $FDA_M2K_HOME. The one root step
# (the udev rule) is printed, not run.
set -euo pipefail
here="$(dirname "$(readlink -f "$0")")"
home="${FDA_M2K_HOME:-$HOME/.local/opt/m2k}"
zip=libm2k-0.9.1-ubuntu-24.04-amd64.zip
mkdir -p "$home/dl" "$home/root"
cd "$home/dl"
[ -f "$zip" ] || curl -fsSL -O "https://github.com/analogdevicesinc/libm2k/releases/download/v0.9.1/$zip"
echo "14c5a1bcdefb42c4dd72e1e20cfe45fdab9190c05a50db002970d60b01568a59  $zip" | sha256sum -c -
unzip -o -q "$zip"
apt-get download -q libiio0=0.25-4build2 libiio-utils=0.25-4build2 libgoogle-glog0v6t64=0.6.0-2.1build1 libgflags2.2=2.2.2-2build1
sha256sum -c - <<'SUMS'
94bfc04a9bb9fabfb40242cf4a3a5a2a5e3d4cf74d7b1ecb4767dbecad4833db  libiio0_0.25-4build2_amd64.deb
0dd33c09e121109a6249184a246fed55113d3b8b48f2abb1e53d53d82c694e06  libiio-utils_0.25-4build2_amd64.deb
956b26bd3d563e678562ef647d947d46a4029361ee07250188480318e7fb924b  libgoogle-glog0v6t64_0.6.0-2.1build1_amd64.deb
93acc6837f4759de9f93b20224f94c438f4f1fcd2b710312236378adb023634e  libgflags2.2_2.2.2-2build1_amd64.deb
SUMS
for f in libiio0_*.deb libiio-utils_*.deb libgoogle-glog0v6t64_*.deb libgflags2.2_*.deb libm2k_0.9.1-1_amd64.deb python3-libm2k_*.deb; do
  dpkg-deb -x "$f" "$home/root"
done
[ -x "$home/venv/bin/python" ] || python3 -m venv "$home/venv"
"$home/venv/bin/pip" install -q --require-hashes --only-binary=:all: -r "$here/m2k_requirements.txt"
echo "$home/root/usr/lib/python3/dist-packages" > "$home/venv/lib/python3.12/site-packages/m2k.pth"
install -m 0644 "$here/93-m2k.rules" "$home/93-m2k.rules"
FDA_M2K_HOME="$home" "$here/m2k_env.sh" python -c 'import libm2k; print("libm2k", libm2k.getVersion(), "imports")'
echo "Root step, once, run by the owner:"
echo "  sudo install -m 0644 $home/93-m2k.rules /etc/udev/rules.d/93-m2k.rules && sudo udevadm control --reload-rules"
