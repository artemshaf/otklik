#!/usr/bin/env bash
# Общий запуск apply-vacancies с AI для профиля.
# Перед вызовом hh_run_ai_apply задайте переменные в settings.env профиля.

hh_run_ai_apply() {
  : "${ACCOUNT:?ACCOUNT не задан (имя папки в ~/.hh-applicant-tool-local)}"
  : "${SEARCH_QUERY:?SEARCH_QUERY не задан}"

  PER_PAGE="${PER_PAGE:-30}"
  TOTAL_PAGES="${TOTAL_PAGES:-10}"
  MAX_RESPONSES="${MAX_RESPONSES:-100}"
  SKIP_TESTS="${SKIP_TESTS:-false}"
  DRY_RUN="${DRY_RUN:-false}"
  USE_AI="${USE_AI:-true}"
  FORCE_COVER_LETTER="${FORCE_COVER_LETTER:-true}"
  REPLY_CHATS_AFTER_APPLY="${REPLY_CHATS_AFTER_APPLY:-false}"
  PROFILE_LABEL="${PROFILE_LABEL:-$ACCOUNT}"

  PROJECT_DIR="${PROJECT_DIR:?PROJECT_DIR не задан}"
  # shellcheck source=scripts/lib/accounts.sh
  source "$PROJECT_DIR/scripts/lib/accounts.sh"

  TOOL="$PROJECT_DIR/.venv/bin/hh-applicant-tool"

  if [[ ! -x "$TOOL" ]]; then
    echo "Не найдено окружение .venv. Запускайте из корня проекта." >&2
    exit 1
  fi

  if ! hh_resolve_account "$ACCOUNT"; then
    exit 1
  fi

  if [[ "$HH_SELECTED_ACCOUNT" != "$ACCOUNT" ]]; then
    echo "Внутренняя ошибка: ожидался аккаунт $ACCOUNT, выбран $HH_SELECTED_ACCOUNT" >&2
    exit 1
  fi

  hh_export_account_env "$HH_SELECTED_ACCOUNT"
  ACCOUNT_DIR="$(hh_account_dir "$HH_SELECTED_ACCOUNT")"
  CANDIDATE_CONTEXT_FILE="$ACCOUNT_DIR/candidate-context.txt"
  PROFILE_ARG="$(hh_account_profile_arg "$HH_SELECTED_ACCOUNT")"

  if [[ ! -r "$CANDIDATE_CONTEXT_FILE" ]]; then
    echo "Не найден профиль кандидата: $CANDIDATE_CONTEXT_FILE" >&2
    echo "Создайте candidate-context.txt для аккаунта «$ACCOUNT»." >&2
    exit 1
  fi

  AI_CONTEXT_FILE="${HH_AI_CONTEXT_LOG:-$ACCOUNT_DIR/ai-context.json}"

  ARGS=(
    -c "$ACCOUNTS_ROOT"
    --profile "$PROFILE_ARG"
  )

  if [[ "$USE_AI" == true ]]; then
    ARGS+=(--use-ai)
  else
    ARGS+=(--no-use-ai)
  fi

  ARGS+=(
    apply-vacancies
    --search "$SEARCH_QUERY"
    --per-page "$PER_PAGE"
    --total-pages "$TOTAL_PAGES"
    --max-responses "$MAX_RESPONSES"
  )

  if [[ "${AI_FILTER:-false}" == true ]]; then
    ARGS+=(--ai-filter)
  else
    ARGS+=(--no-ai-filter)
  fi
  export HH_PROFILE_CONTEXT=1
  export HH_PROFILE_SYSTEM="${BASE_SYSTEM_PROMPT:-}"
  export HH_PROFILE_MESSAGE="${MESSAGE_PROMPT:-}"
  export HH_PROFILE_INTERVAL="${APPLY_INTERVAL:-0}"

  if [[ -n "${RESUME_ID:-}" ]]; then
    ARGS+=(--resume-id "$RESUME_ID")
  fi

  if [[ -n "${SEARCH_FIELD:-}" ]]; then
    ARGS+=(--search-field "$SEARCH_FIELD")
  fi

  if [[ -n "${SEARCH_AREA:-}" ]]; then
    SEARCH_AREA_IDS=()
    read -r -a SEARCH_AREA_IDS <<< "$SEARCH_AREA"
    if ((${#SEARCH_AREA_IDS[@]})); then
      ARGS+=(--area "${SEARCH_AREA_IDS[@]}")
    fi
  fi

  if [[ "$FORCE_COVER_LETTER" == true ]]; then
    ARGS+=(--force-cover-letter)
  else
    ARGS+=(--no-force-cover-letter)
  fi

  if [[ "$SKIP_TESTS" == true ]]; then
    ARGS+=(--skip-tests)
  fi

  if [[ "$DRY_RUN" == true ]]; then
    ARGS+=(--dry-run)
  fi

  echo "Профиль:  $PROFILE_LABEL"
  echo "Аккаунт:  $HH_SELECTED_ACCOUNT"
  echo "Поиск:    $SEARCH_QUERY"
  [[ -z "${SEARCH_AREA:-}" ]] || echo "Регион:   $SEARCH_AREA"
  [[ -z "${RESUME_ID:-}" ]] || echo "Резюме:   $RESUME_ID"
  echo "AI:       $USE_AI"
  echo "Папка:    $ACCOUNT_DIR"
  echo "Логи:     $ACCOUNT_DIR/log.txt"
  echo "AI-лог:   $AI_CONTEXT_FILE"
  echo

  if [[ "$DRY_RUN" != true ]]; then
    read -r -p "Отправить до $MAX_RESPONSES откликов ($SEARCH_QUERY) для $PROFILE_LABEL? [y/N] " answer
    [[ "$answer" =~ ^[Yy]$ ]] || exit 0
  fi

  "$TOOL" "${ARGS[@]}"

  if [[ "$REPLY_CHATS_AFTER_APPLY" == true && "$DRY_RUN" != true ]]; then
    CHAT_ARGS=(
      -c "$ACCOUNTS_ROOT"
      --profile "$PROFILE_ARG"
    )
    if [[ "$USE_AI" == true ]]; then
      CHAT_ARGS+=(--use-ai)
    else
      CHAT_ARGS+=(--no-use-ai)
    fi
    CHAT_ARGS+=(reply-chats --resume-id "$RESUME_ID")

    echo
    echo "Отклики обработаны. Перехожу к чатам для резюме $RESUME_ID."
    echo "Reply-chats работает в цикле; остановить можно Ctrl+C."
    "$TOOL" "${CHAT_ARGS[@]}"
  fi
}
