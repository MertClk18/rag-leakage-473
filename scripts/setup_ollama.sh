#!/usr/bin/env bash
# Ollama kurulumu + deneyde kullanılacak modellerin çekilmesi.
# Kullanım:  bash scripts/setup_ollama.sh            # tüm modeller
#            MODELS="llama3.1:8b bge-m3" bash scripts/setup_ollama.sh
set -euo pipefail

DEFAULT_MODELS=(
  llama3.1:8b      # Worker/Manager adayı 1
  gemma2:9b        # Worker/Manager adayı 2
  qwen2.5:7b       # Inspector adayı (Refia)
  llama-guard3:8b  # Inspector adayı (Refia)
  mistral:7b       # Judge (Enes)
  bge-m3           # Embedding (Enes)
)
read -r -a MODEL_LIST <<< "${MODELS:-${DEFAULT_MODELS[*]}}"
HOST="${OLLAMA_HOST:-http://localhost:11434}"
[[ "$HOST" == http* ]] || HOST="http://$HOST"

if ! command -v ollama >/dev/null 2>&1; then
  case "$(uname -s)" in
    Linux)  echo ">> Ollama kuruluyor..."; curl -fsSL https://ollama.com/install.sh | sh ;;
    Darwin) echo ">> macOS: 'brew install ollama' veya https://ollama.com/download"; exit 1 ;;
    *)      echo ">> Windows: https://ollama.com/download adresinden kurun"; exit 1 ;;
  esac
fi

if ! curl -sf "$HOST/api/version" >/dev/null; then
  echo ">> Ollama servisi başlatılıyor (log: /tmp/ollama.log)"
  nohup ollama serve >/tmp/ollama.log 2>&1 &
  for _ in $(seq 1 30); do curl -sf "$HOST/api/version" >/dev/null && break; sleep 1; done
fi
echo ">> Ollama $(curl -s "$HOST/api/version")"

for m in "${MODEL_LIST[@]}"; do
  echo ">> pull $m"
  ollama pull "$m"
done

echo
ollama list
cat <<'EOF'

Sonraki adım: hangi modellerin aynı anda belleğe sığdığını test et:
  python scripts/check_models.py --out model_report.json

Aynı anda birden fazla model tutmak için servis ortam değişkenleri:
  OLLAMA_MAX_LOADED_MODELS=4   # bellekte tutulacak model sayısı
  OLLAMA_NUM_PARALLEL=1        # deterministik koşu için 1 önerilir
EOF
