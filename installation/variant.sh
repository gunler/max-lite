# All that tells this MAX Lite from the other one, which can be installed or on the same USB
# stick beside it. The packaging scripts read it too, so only plain NAME=VALUE lines.
NAME="MAX Lite 007"
ID=max-lite-007
FOLDER=MAX-Lite-007
PORT=8087
MODEL_PORT=8107
SEARCH_PORT=8108
WINDOWS_PORT=8767
WINDOWS_MODEL_PORT=18770
WINDOWS_SEARCH_PORT=18771
ANDROID_ID=se.maxlite.max007
ANDROID_PORT=8767
OTHER_NAME="MAX Lite"
OTHER_ID=max-lite
OTHER_PORTS="8080 8100 8101"

# Uncensored, and not measured against the other model.
MODEL=gemma-4-E2B-it-ultra-uncensored-heretic-Q4_K_M.gguf
MODEL_URL=https://huggingface.co/llmfan46/gemma-4-E2B-it-ultra-uncensored-heretic-GGUF/resolve/e16997210b96c34c4dbd61a452765819db5f0c0e/$MODEL
MODEL_SHA=b458a896b652de933a587a660c21a4b2516f936934db328ae44bbad7a4518ac5
MODEL_BYTES=3427879136
# Lets the model see pictures.
VISION=gemma-4-E2B-it-mmproj-BF16.gguf
VISION_URL=https://huggingface.co/llmfan46/gemma-4-E2B-it-ultra-uncensored-heretic-GGUF/resolve/e16997210b96c34c4dbd61a452765819db5f0c0e/$VISION
VISION_SHA=d460bb51ce5115232a723a7366694c8ee70d8aa8f60159d182a1da0777d10db3
VISION_BYTES=986833408
