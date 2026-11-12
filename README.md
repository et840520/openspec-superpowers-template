# OpenSpec × Superpowers workspace template

這個 template 是 spec repo 的起點。它用 OpenSpec 管理規格，用 Superpowers 管理實作。子專案是獨立的 repo，由 `bootstrap.sh` clone 到這個目錄內。

已測試的版本：OpenSpec 2.0.0、Superpowers 7.0.0。

## 內容

| 路徑 | 用途 |
|---|---|
| `CLAUDE.md` | 每個 session 都載入的規則：行為的定義、分流、把關、Superpowers 的覆寫 |
| `.claude/rules/change-flow.md` | 處理 change 時的程序。讀寫 `openspec/changes/` 時載入 |
| `.claude/settings.json`、`.claude/hooks/` | 兩個 Claude Code hook |
| `tools/check_overlap.py` | 檢查重疊的 change、重複的 scenario ID、過期的 delta |
| `tools/check_scenarios.py` | 檢查 change 的每條 scenario 都有測試 |
| `.github/workflows/spec-checks.yml` | 在 PR 上執行 `openspec validate` 和 `check_overlap.py` |
| `.github/pull_request_template.md` | spec repo 的 PR template |
| `templates/subproject/` | 子專案的 `CLAUDE.md` 和 PR template |
| `bootstrap.sh`、`repos.yaml` | clone 子專案，建立第二個 workspace |

## 設定步驟

1. 在 GitHub 上按「Use this template」建立新的 repo 並 clone。也可以複製這個目錄，執行 `git init -b main`，建立第一個 commit 再 push。
2. 在 GitHub 設定 `main` 的 branch protection：必須經過 PR，必須通過 `spec-checks`。
3. 編輯 `repos.yaml`，填入子專案的 URL。執行 `./bootstrap.sh`。
4. 執行 `npx @fission-ai/openspec@2.0.0 init --tools claude`，安裝 OpenSpec 的 skill。
5. 在 Claude Code 安裝 Superpowers plugin。
6. 編輯 `CLAUDE.md` 的「子專案地圖」。
7. 把 `templates/subproject/CLAUDE.md` 複製到每個子專案的根目錄並填寫。把 `templates/subproject/pull_request_template.md` 複製到每個子專案的 `.github/`。
8. 從這個目錄啟動 Claude Code。

## 兩個 hook

| hook | 作用 |
|---|---|
| `guard_delta.py` | delta 已經在 `main` 上時，只有名稱以 `-proposal` 結尾的 branch 可以修改它 |
| `guard_main_commit.py` | 禁止在 spec repo 的 `main` 上 commit 或 merge。子專案不受影響 |

base branch 不是 `main` 時，設定環境變數 `SPEC_BASE_BRANCH`。

hook 只對 Claude Code 的 Edit、Write 和 Bash 工具有效。agent 用 shell 指令直接改寫檔案時，`guard_delta.py` 不會攔截。CI 和 branch protection 是最後的把關。

## 平行處理第二個 change

每個子專案只有一份 checkout，所以一個 workspace 同時只處理一個 change。

```
./bootstrap.sh --new ../workspace-2 <change>
```

## 限制

- `check_scenarios.py` 需要 spec repo 和所有子專案在同一個 workspace，所以沒有放進 CI。agent 依 `change-flow.md` 在本機執行。
- `check_overlap.py` 的過期檢查以 delta 的最後一次 commit 為基準。living spec 改變後，為了其他原因 commit 同一份 delta，會清除過期的狀態。
- CI 把重疊和過期的 delta 顯示成 PR 上的警告，不會讓檢查失敗。archive 的 PR 會讓重疊的 delta 過期，所以過期不能是錯誤。過期的 delta 要另開 `-proposal` PR 更新。
- private repo 在 GitHub 免費方案不能設定 branch protection。這時只有 hook 防止直接 commit 到 `main`。
