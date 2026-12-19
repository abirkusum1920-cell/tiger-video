#!/bin/bash
# state/ ফাইলের হিসাব GitHub-এ পাঠানো।
# দুটো কাজ একসাথে চললে মাঝে মাঝে মিল হয় না — তখন দৈনিক গণনার ফাইলটা (quota) সার্ভারের কপি রেখে আবার চেষ্টা।
for i in 1 2 3 4 5; do
  if git pull --rebase -q 2>/dev/null && git push -q 2>/dev/null; then
    echo "✅ হিসাব GitHub-এ গেছে"; exit 0
  fi
  n=0
  while { [ -d .git/rebase-merge ] || [ -d .git/rebase-apply ]; } && [ $n -lt 5 ]; do
    n=$((n+1))
    BAD=0
    for f in $(git diff --name-only --diff-filter=U); do
      if [ "$f" = "state/quota-video.json" ]; then git checkout --ours -- "$f" && git add "$f"; else BAD=1; fi
    done
    if [ $BAD = 1 ]; then git rebase --abort; break; fi
    GIT_EDITOR=true git rebase --continue >/dev/null 2>&1 || { git rebase --abort 2>/dev/null; break; }
  done
  sleep 5
done
echo "⚠️ হিসাব GitHub-এ যায়নি"; exit 1
