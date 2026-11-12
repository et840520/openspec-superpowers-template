---
paths:
  - "openspec/changes/**"
---
# 提案
- propose 時執行 tools/check_overlap.py，並逐條比對 living spec 同一 capability 的 requirement。
  有重疊或矛盾就先告訴我。
- delta 的 MODIFIED 要寫完整的 requirement，包含全部現有 scenario。
- 每條 scenario 有一個 ID，例如 AUTH-001。
- tasks.md 每項標註子專案。跨子專案的 scenario 列在 e2e 項目。
- proposal PR 的 branch 是 <change>-proposal，含 proposal、delta、tasks.md 和 contracts/。
  proposal 的 contracts_tag 寫明合併後要打的 tag。
- contracts 的變更必須向後相容：上一個 tag 的 client 測試對新 backend 全部通過，
  沒有移除欄位，也沒有新增 required 的 request 欄位。
  做不到時使用 feature flag，開與關各有一條 scenario。

# 實作
- proposal PR 合併後，先打 contracts 的 tag。
- 預設順序：contracts → backend → frontend → infra。合併順序與它相同。
- 調整 tasks.md 的順序要寫明原因。新增 task 視為擴大範圍，先問我。
- 每項 task 先寫會失敗的測試。測試名稱帶 scenario ID，連字號改成底線：AUTH_001。
  描述行為不變的 scenario 可以直接通過，在 tasks.md 標註 regression guard。
- 大變更的 plan 存到 openspec/changes/<change>/plan.md，技術決策寫在 design.md。
  plan 只能從 tasks.md 與 delta 推導，不得擴大範圍。每完成一項就勾選 tasks.md。
- 修改 delta 要另開 PR，branch 名稱以 -proposal 結尾。先重新執行提案的檢查，我合併後才繼續。

# 驗證與 PR
- 完成前跑完整測試與 e2e 測試，並執行 tools/check_scenarios.py <change>。
- 每個 repo 各自 commit、各自開 PR。branch 與 PR 標題使用 change 名稱。
- PR 描述用 commit permalink 連回 proposal，並寫明分流類別、理由和合併順序。

# 歸檔
- 子專案的 PR 全部合併後才 archive。先確認 tasks.md 全部勾選，再呼叫 openspec-archive-change。
- archive 用 `openspec archive <change> -y` 執行。不得手動修改 living spec 或搬移目錄。
- archive 的結果與 e2e、tasks.md 的勾選放進 spec repo 的 <change> PR，最後合併。
- 最後一個 PR 合併後執行 tools/check_overlap.py。過期的 delta 要另開 PR 更新，由我合併。
