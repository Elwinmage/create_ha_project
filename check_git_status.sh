#!/bin/bash

GREEN='\033[0;32m'
RED='\033[0;31m'
BLUE='\033[0;34m'
ORANGE='\033[0;33m'
NC='\033[0m'

clear
echo "Vérification des dépôts Git..."
echo "--------------------------------------------------------"

for dir in */; do
  if [ -d "$dir/.git" ]; then
    cd "$dir" || continue

    # Récupérer l'état du serveur sans impacter le travail local
    git fetch origin --quiet 2>/dev/null

    BRANCH=$(git rev-parse --abbrev-ref HEAD 2>/dev/null)
    UPSTREAM=$(git rev-parse --abbrev-ref @{upstream} 2>/dev/null)
    
    # 1. Test des modifications locales (fichiers modifiés, non suivis, indexés)
    DIRTY=$(git status --porcelain)

    # 2. Test de désynchronisation avec le distant
    AHEAD_BEHIND=""
    if [ -n "$UPSTREAM" ]; then
      COUNTS=$(git rev-list --left-right --count HEAD..."$UPSTREAM" 2>/dev/null)
      AHEAD=$(echo "$COUNTS" | awk '{print $1}')
      BEHIND=$(echo "$COUNTS" | awk '{print $2}')
      
      [ "$AHEAD" -gt 0 ] && AHEAD_BEHIND="+$AHEAD"
      [ "$BEHIND" -gt 0 ] && AHEAD_BEHIND="${AHEAD_BEHIND:+$AHEAD_BEHIND/}-$BEHIND"
    else
      AHEAD_BEHIND="pas d'upstream"
    fi

    # 3. Calcul de la couverture si le script existe
    COVERAGE_STR=""
    if [ -x "scripts/coverage.sh" ]; then
      RAW_OUT=$(scripts/coverage.sh 2>/dev/null)
      
      if [ -n "$RAW_OUT" ]; then
        VAL=""
        # Cas 1 : Présence de line-rate="..."
        if echo "$RAW_OUT" | grep -q 'line-rate='; then
          VAL=$(echo "$RAW_OUT" | grep 'line-rate=' | tail -n 1 | sed -E 's/.*line-rate="([^"]+)".*/\1/')
        # Cas 2 : Présence d'un pourcentage (ex: 97.6% ou 100%)
        elif echo "$RAW_OUT" | grep -qE '[0-9]+(\.[0-9]+)?%'; then
          VAL=$(echo "$RAW_OUT" | grep -oE '[0-9]+(\.[0-9]+)?%' | tail -n 1 | tr -d '%')
        fi

        if [ -n "$VAL" ]; then
          # Calcul portable du pourcentage entier avec awk standard
          PCT=$(echo "$VAL" | awk '{
            v = $1 + 0;
            if (v <= 1) { v = v * 100; }
            printf "%d", v + 0.5;
          }')

          if [ -n "$PCT" ]; then
            COLOR=$BLUE
            [ "$PCT" -lt 100 ] && COLOR=$ORANGE

            COVERAGE_STR=" ${COLOR}${PCT}%${NC}"
          fi
        fi
      fi
    fi

    # 4. Workflow summary: latest run of each workflow (repo-wide)
    WF_STR=""
    WF_FAILED=""
    if command -v gh &>/dev/null && command -v jq &>/dev/null; then
      # gh lists newest runs first, so the first item of each group is the latest run
      WF_ROWS=$(gh run list -L 30 --json workflowName,status,conclusion,headBranch 2>/dev/null \
        | jq -r 'group_by(.workflowName)[] | .[0] | "\(.conclusion // .status)\t\(.workflowName)\t(\(.headBranch))"' 2>/dev/null)

      WF_TOTAL=0
      WF_OK=0
      while IFS=$'\t' read -r status name branch; do
        [ -z "$name" ] && continue
        WF_TOTAL=$((WF_TOTAL + 1))

        if [ "$status" = "success" ]; then
          WF_OK=$((WF_OK + 1))
          continue
        fi

        # Keep only non-successful workflows for the detail block
        LINE_TXT=$(printf "%-12s %-30s %s" "$status" "$name" "$branch")
        if echo "$status" | grep -qE "failure|cancelled|startup_failure|timed_out"; then
          LINE_COLOR=$RED
        else
          # in_progress, queued, skipped, etc.
          LINE_COLOR=$ORANGE
        fi
        WF_FAILED="${WF_FAILED}       ${LINE_COLOR}${LINE_TXT}${NC}\n"
      done <<< "$WF_ROWS"

      if [ "$WF_TOTAL" -gt 0 ]; then
        WF_COLOR=$GREEN
        [ "$WF_OK" -ne "$WF_TOTAL" ] && WF_COLOR=$RED
        WF_STR=" ${WF_COLOR}(${WF_OK}/${WF_TOTAL})${NC}"
      fi
    fi

    # 5. Affichage du statut du dépôt
    if [ "$BRANCH" == "main" ]; then
      BRANCH_DISP="${ORANGE}${BRANCH}${NC}"
    else
      BRANCH_DISP="${GREEN}${BRANCH}${NC}"
    fi

    if [ -z "$DIRTY" ] && [ -n "$UPSTREAM" ] && [ "$AHEAD" -eq 0 ] && [ "$BEHIND" -eq 0 ]; then
      echo -e "[ ${GREEN}UP TO DATE${NC}  ] $dir (Branche: $BRANCH_DISP)$WF_STR$COVERAGE_STR"
    else
      REASONS=""
      [ -n "$DIRTY" ] && REASONS="modifs locales non commit"
      if [ -n "$AHEAD_BEHIND" ] && [ "$AHEAD_BEHIND" != "pas d'upstream" ]; then
        REASONS="${REASONS:+$REASONS | }distant: $AHEAD_BEHIND"
      elif [ "$AHEAD_BEHIND" = "pas d'upstream" ]; then
        REASONS="${REASONS:+$REASONS | }pas de branche distante"
      fi

      echo -e "[ ${RED}NEEDS SYNC${NC}  ] $dir (Branche: $BRANCH_DISP - $REASONS)$WF_STR$COVERAGE_STR"
    fi

    # 6. Detail block, only when at least one workflow is not successful
    if [ -n "$WF_FAILED" ]; then
      echo -e "   └── Derniers runs en echec par Workflow :"
      echo -ne "$WF_FAILED"
    fi

    echo ""
    cd ..
  fi
done

echo "--------------------------------------------------------"
