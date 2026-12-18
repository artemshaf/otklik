#!/usr/bin/env bash
# Общие функции для работы с несколькими аккаунтами.
#
# Структура:
#   ~/.hh-applicant-tool-local/          ← ACCOUNTS_ROOT
#     artem/
#       config.json
#       candidate-context.txt
#       log.txt
#       ai-context.json
#     second/
#       ...
#
# Каждая подпапка — отдельный аккаунт. Логи и конфиг лежат внутри неё.

: "${ACCOUNTS_ROOT:=${HH_ACCOUNTS_DIR:-${HH_CONFIG_DIR:-$HOME/.hh-applicant-tool-local}}}"

# Команды hh-applicant-tool (имя + алиасы). Первый аргумент, если не из списка —
# считается именем аккаунта.
_HH_TOOL_COMMANDS=(
  apply-vacancies apply apply-similar
  authorize authenticate auth login
  call-api api check-proxy
  clear-negotiations delete-negotiations
  clear-skipped clear-skipped-vacancies
  clone-resume config create-resume install
  list-resumes ls-resumes resumes log logout exit
  migrate-db migrate query sql
  refresh-token refresh
  reply-employers reply-empls reply-chats reall
  settings setting test-session ui uninstall
  update-resumes update whoami id
)

hh_is_tool_command() {
  local cmd="$1"
  local known
  for known in "${_HH_TOOL_COMMANDS[@]}"; do
    [[ "$cmd" == "$known" ]] && return 0
  done
  return 1
}

hh_is_valid_account_name() {
  local name="$1"
  [[ "$name" == "default" ]] && return 0
  [[ "$name" =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]*$ ]]
}

hh_parse_requested_account() {
  # Если первый аргумент — не команда утилиты, это имя аккаунта.
  HH_PARSED_ACCOUNT=""
  HH_PARSED_REMAINING_ARGS=("$@")
  if [[ $# -gt 0 && "$1" != -* ]] && ! hh_is_tool_command "$1"; then
    if hh_is_valid_account_name "$1"; then
      HH_PARSED_ACCOUNT="$1"
      HH_PARSED_REMAINING_ARGS=("${@:2}")
    fi
  fi
}

hh_is_authorize_command() {
  case "${1:-}" in
    authorize|authenticate|auth|login) return 0 ;;
    *) return 1 ;;
  esac
}

hh_list_account_names() {
  local name dir
  if hh_account_has_config "$ACCOUNTS_ROOT"; then
    echo "default"
  fi
  if [[ -d "$ACCOUNTS_ROOT" ]]; then
    shopt -s nullglob
    for dir in "$ACCOUNTS_ROOT"/*/; do
      [[ -d "$dir" ]] || continue
      name="$(basename "$dir")"
      [[ "$name" == .* ]] && continue
      if hh_account_has_config "$dir"; then
        echo "$name"
      fi
    done
    shopt -u nullglob
  fi
}

hh_account_has_config() {
  local dir="$1"
  [[ -f "$dir/config.json" || -f "$dir/config.toml" || -f "$dir/token.json" ]]
}

hh_account_dir() {
  local account="$1"
  if [[ "$account" == "default" ]]; then
    echo "$ACCOUNTS_ROOT"
  else
    echo "$ACCOUNTS_ROOT/$account"
  fi
}

hh_account_profile_arg() {
  local account="$1"
  if [[ "$account" == "default" ]]; then
    echo "."
  else
    echo "$account"
  fi
}

hh_resolve_account() {
  local requested="${1:-}"
  local allow_new="${2:-false}"

  if [[ -n "$requested" ]]; then
    if [[ "$requested" == "default" ]]; then
      if ! hh_account_has_config "$ACCOUNTS_ROOT" && [[ "$allow_new" != true ]]; then
        echo "Аккаунт «default» не найден в $ACCOUNTS_ROOT" >&2
        echo "Создайте: ./start-account.sh default authorize --manual" >&2
        return 1
      fi
      HH_SELECTED_ACCOUNT="default"
      return 0
    fi
    if ! hh_is_valid_account_name "$requested"; then
      echo "Некорректное имя аккаунта «$requested»." >&2
      echo "Допустимы буквы, цифры, _ и - (не с точки)." >&2
      return 1
    fi
    if ! hh_account_has_config "$ACCOUNTS_ROOT/$requested"; then
      if [[ "$allow_new" == true ]]; then
        HH_SELECTED_ACCOUNT="$requested"
        return 0
      fi
      echo "Аккаунт «$requested» не найден в $ACCOUNTS_ROOT/$requested" >&2
      echo "Создайте: ./start-account.sh $requested authorize --manual" >&2
      return 1
    fi
    HH_SELECTED_ACCOUNT="$requested"
    return 0
  fi

  if [[ -n "${HH_PROFILE_ID:-}" && "$HH_PROFILE_ID" != "." ]]; then
    hh_resolve_account "$HH_PROFILE_ID"
    return
  fi

  mapfile -t accounts < <(hh_list_account_names)
  if [[ "${#accounts[@]}" -eq 0 ]]; then
    echo "Нет аккаунтов в $ACCOUNTS_ROOT" >&2
    echo "Создайте: ./start-account.sh <имя> authorize" >&2
    return 1
  fi
  if [[ "${#accounts[@]}" -eq 1 ]]; then
    HH_SELECTED_ACCOUNT="${accounts[0]}"
    return 0
  fi

  echo "Доступные аккаунты в $ACCOUNTS_ROOT:" >&2
  local i=1
  for name in "${accounts[@]}"; do
    echo "  $i) $name" >&2
  done
  echo >&2
  read -r -p "Выберите аккаунт [1-${#accounts[@]}]: " choice
  if [[ ! "$choice" =~ ^[0-9]+$ ]] || (( choice < 1 || choice > ${#accounts[@]} )); then
    echo "Неверный выбор." >&2
    return 1
  fi
  HH_SELECTED_ACCOUNT="${accounts[$((choice - 1))]}"
}

hh_export_account_env() {
  local account="$1"
  export HH_SELECTED_ACCOUNT="$account"
  export HH_ACCOUNT_DIR
  HH_ACCOUNT_DIR="$(hh_account_dir "$account")"
  export HH_PROFILE_ID
  HH_PROFILE_ID="$(hh_account_profile_arg "$account")"
  export HH_CONFIG_DIR="$ACCOUNTS_ROOT"
}

hh_tool_args_for_account() {
  local account="$1"
  echo -c "$ACCOUNTS_ROOT" --profile "$(hh_account_profile_arg "$account")"
}
