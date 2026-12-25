# All that tells this MAX Lite from the other one, which can be installed or on the same USB
# stick beside it. The packaging scripts read it too, so only plain NAME=VALUE lines.
NAME="MAX Lite"
ID=max-lite
FOLDER=MAX-Lite
PORT=8080
MODEL_PORT=8100
SEARCH_PORT=8101
WINDOWS_PORT=8760
WINDOWS_MODEL_PORT=18760
WINDOWS_SEARCH_PORT=18761
ANDROID_ID=se.maxlite
ANDROID_PORT=8760
OTHER_NAME="MAX Lite 007"
OTHER_ID=max-lite-007
OTHER_PORTS="8087 8107 8108"

MODEL=Nemotron-3.5-Bolt-E2B-Q4_K_M.gguf
MODEL_URL=https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Bolt-E2B-2GB/resolve/2d9e14bfc11f514814d65fd3c1f7126ded6cc524/$MODEL
MODEL_SHA=ca72b685d193c997f7a118aa00d95bf82b6ca69de7b91e540b4b602ac570c014
MODEL_BYTES=4094252352
# Lets the model see pictures.
VISION=NVIDIA-Nemotron-3.5-Bolt-E2B-BF16.mmproj-Q8_0.gguf
VISION_URL=https://huggingface.co/mradermacher/NVIDIA-Nemotron-3.5-Bolt-E2B-BF16-GGUF/resolve/97ac11af5611b2887ff5cb69b725bd2f241eb252/$VISION
VISION_SHA=0d31b023dfcd616828fc0910f2c8caafa9e57ef526884a2218873052885ee6ba
VISION_BYTES=557369088
