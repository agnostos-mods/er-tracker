# Toolchain image: Python for server and extraction, plus the Oodle shim.
# The code itself is mounted, so editing the UI never needs a rebuild.
FROM registry.fedoraproject.org/fedora:45 AS build
RUN dnf -y install --setopt=install_weak_deps=False git cmake make gcc-c++ python3 python3-pip
# The commit id pins linoodle, and through it the pe-parse submodule.
# -w: pe-parse builds with -Werror and trips over warnings in newer GCC.
RUN git clone https://github.com/McSimp/linoodle.git /src \
 && git -C /src checkout 90b8d825f7f89272f03f52b5d1db4708e07eb83f \
 && git -C /src submodule update --init --recursive \
 && cmake -S /src -B /build -DCMAKE_BUILD_TYPE=Release \
      '-DCMAKE_CXX_FLAGS=-include cstdint -include utility -w' \
 && cmake --build /build --target linoodle -j"$(nproc)"
COPY requirements.txt /requirements.txt
RUN python3 -m venv /opt/venv \
 && /opt/venv/bin/pip install --no-cache-dir --only-binary=:all: --require-hashes -r /requirements.txt

FROM registry.fedoraproject.org/fedora:45
RUN dnf -y install --setopt=install_weak_deps=False python3 libstdc++ && dnf clean all
COPY --from=build /build/liblinoodle.so /opt/liblinoodle.so
COPY --from=build /opt/venv /opt/venv
ENV PYTHONDONTWRITEBYTECODE=1 ER_LINOODLE=/opt/liblinoodle.so ER_GAME_DIR=/game
RUN /opt/venv/bin/python -c 'import zstandard, Crypto, PIL'
