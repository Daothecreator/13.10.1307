#!/usr/bin/env bash
set -euo pipefail

CONTAINER_RT="${CONTAINER_RT:-docker}"
CONTAINER_NAME="edam-studio"
EDAM_HOME="${XDG_DATA_HOME:-$HOME/.local/share}/edam-studio"
MODELS_DIR="$EDAM_HOME/models"
OUT_DIR="$EDAM_HOME/generated"

usage() {
    cat <<USAGE
Usage: edam-auto <command> [options] [models_or_files...]
Commands:
  synth [--fast|--full] [--net] <model|.edam>...  Compile .edam -> Solidity + Z3 tests
  verify <test|coverage|resumo|experiment_data> [zip_file]
  smoke | shell | status
USAGE
    exit 1
}

ensure_running() {
    if ! $CONTAINER_RT ps --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
        systemctl --user start edam-studio.service
        sleep 3
    fi
}

resolve_models() {
    RESOLVED_MODELS=()
    for arg in "$@"; do
        if [[ -f "$arg" ]]; then
            cp -f "$arg" "$MODELS_DIR/"
            base="$(basename "$arg" .edam)"
            RESOLVED_MODELS+=("$base")
        else
            RESOLVED_MODELS+=("$arg")
        fi
    done
}

cmd="${1:-}"
[[ -z "$cmd" ]] && usage
shift

case "$cmd" in
    smoke)
        ensure_running
        $CONTAINER_RT exec "$CONTAINER_NAME" edam-cli cop --mode 4 \
            --number_symbolic_traces 10 --number_transition_per_trace 2
        ls -lh "$OUT_DIR"
        ;;
    synth)
        ensure_running
        MODE=4; PROFILE="fast"; EXTRA_ARGS=(); RAW_MODELS=()
        while [[ $# -gt 0 ]]; do
            case "$1" in
                --net)  MODE=3; shift ;;
                --fast) PROFILE="fast"; shift ;;
                --full) PROFILE="full"; shift ;;
                --*)    EXTRA_ARGS+=("$1" "$2"); shift 2 ;;
                *)      RAW_MODELS+=("$1"); shift ;;
            esac
        done
        [[ ${#RAW_MODELS[@]} -eq 0 ]] && usage
        resolve_models "${RAW_MODELS[@]}"
        if [[ "$PROFILE" == "full" ]]; then
            TRANSITIONS=$([[ "$MODE" -eq 3 ]] && echo 50 || echo 20)
            TRACE_ARGS=(--probability_new_participant 0.1 --number_symbolic_traces 2000 --number_transition_per_trace "$TRANSITIONS" --number_real_traces 5 --max_fail_try 5)
        else
            TRACE_ARGS=(--probability_new_participant 0.1 --number_symbolic_traces 50 --number_transition_per_trace 5 --number_real_traces 2 --max_fail_try 3)
        fi
        $CONTAINER_RT exec "$CONTAINER_NAME" edam-cli "${RESOLVED_MODELS[@]}" --mode "$MODE" "${TRACE_ARGS[@]}" "${EXTRA_ARGS[@]}"
        ;;
    verify)
        ensure_running
        STAGE="${1:-test}"; ZIP_ARG="${2:-}"
        if [[ -z "$ZIP_ARG" ]]; then
            ZIP_PATH="$(ls -1t "$OUT_DIR"/*.zip 2>/dev/null | head -n1 || true)"
            [[ -z "$ZIP_PATH" ]] && { echo "[!] No generated .zip found in $OUT_DIR"; exit 1; }
            ZIP_NAME="$(basename "$ZIP_PATH")"
        else
            ZIP_NAME="$(basename "$ZIP_ARG")"
        fi
        case "$STAGE" in
            test|coverage) $CONTAINER_RT exec "$CONTAINER_NAME" bash -c "cd /app/Studio && CLI/cli.sh .run test '$ZIP_NAME' $STAGE" ;;
            resumo)        $CONTAINER_RT exec "$CONTAINER_NAME" bash -c "cd /app/Studio && CLI/cli.sh .run resumo '$ZIP_NAME'" ;;
            experiment_data) $CONTAINER_RT exec "$CONTAINER_NAME" bash -c "cd /app/Studio && CLI/cli.sh .run experiment_data" ;;
            *) echo "[!] Unknown verify stage: $STAGE"; exit 1 ;;
        esac
        ;;
    shell)  ensure_running; $CONTAINER_RT exec -it "$CONTAINER_NAME" bash -c "cd /app/Studio && exec bash" ;;
    status) systemctl --user status edam-studio.service --no-pager || true; ls -lh "$OUT_DIR" ;;
    *)      usage ;;
esac
