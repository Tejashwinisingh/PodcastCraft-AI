let
  pkgs = import <nixpkgs> {};
in
pkgs.mkShell {
  name = "podcastcraft-ai";

  buildInputs = with pkgs; [
    python312
    stdenv.cc.cc.lib
    zlib
    glib
    libsndfile
    ffmpeg
    espeak-ng
    ollama
    nodejs_22
    git
    curl
    lsof
  ];

  shellHook = ''
    export LD_LIBRARY_PATH="${pkgs.lib.makeLibraryPath [
      pkgs.stdenv.cc.cc.lib
      pkgs.zlib
      pkgs.glib
      pkgs.libsndfile
      pkgs.espeak-ng
    ]}:$LD_LIBRARY_PATH"

    # NVIDIA CUDA library access
    export LD_LIBRARY_PATH="/run/opengl-driver/lib:$LD_LIBRARY_PATH"

    export PHONEMIZER_ESPEAK_LIBRARY="${pkgs.espeak-ng}/lib/libespeak-ng.so"

    if [ ! -d .venv ]; then
      python -m venv .venv
    fi

    source .venv/bin/activate

    echo "===================================="
    echo "PodcastCraft AI Environment Ready"
    echo "===================================="

    python --version
  '';
}