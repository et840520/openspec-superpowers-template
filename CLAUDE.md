# 子專案地圖
- frontend_code/：<一句話說明用途>。build 與 test 指令見該目錄的 CLAUDE.md。
- backend_code/：<一句話說明用途>。build 與 test 指令見該目錄的 CLAUDE.md。
- infra_iac/：<一句話說明用途>。指令見該目錄的 CLAUDE.md。
- contracts/：OpenAPI 與事件 schema。e2e/：跨子專案的 scenario 測試。project_doc/：架構、ADR、runbook。

# 行為與分流
- 「行為」指呼叫端、使用者或其他系統可觀察的結果：API 回應、錯誤碼與錯誤訊息、
  token 與 session 的效期、限制、其他系統讀取的資料與 log。spec 沒寫到的也算。
- 需要轉換既有資料的變更也算行為變更。只供除錯的 log 不算。
- 回應速度不算，除非 spec 已寫明效能需求。
- 改變系統行為前，先開 OpenSpec change。我合併 proposal PR 後才能實作。
  終端機內的回覆不算確認。不得直接 commit 到 spec repo 的 main。
- 開 change 或讀寫 openspec/changes/ 之前，先讀 .claude/rules/change-flow.md。
  處理 change 的期間，context 中沒有它的內容時（例如 /compact 之後），重新讀它。
- 不確定行為有沒有改變時，先問我。

# 不必開 change 的情況
- 修 bug 且 spec 已寫明正確行為：直接寫失敗測試、修正、驗證。spec 沒寫到時，開 change 用 ADDED 補上。
- 純重構、行為不變：不動 spec，測試全過即可。連帶改到行為時，還原差異。不能還原就開 change。
- 相依套件升級、效能調整、安全性修補、設定值變更：先列出外部可觀察的差異。沒有差異比照純重構，有差異就開 change。
- 只修正 contracts 使它符合現有行為：不開 change，仍要我確認，並獨立合併、打 tag。
- 文件、錯字、註解，以及不在 spec、contracts 與測試斷言內的前端文案：直接改。
- feature flag 本身不開 change。它包住的行為必須屬於已確認的 change。

# 一定要開 change 的情況
- 要改 spec 沒寫到的行為：用 ADDED requirement 寫下新行為。
- 移除 endpoint 或功能：先確認沒有呼叫端。
- 緊急修補且行為有變：不省略確認。

# Superpowers
- brainstorming 結束後呼叫 openspec-propose，結論寫成 proposal 與 delta。
  不寫 docs/superpowers/specs/ 的 design doc，不執行 builder check，不直接呼叫 writing-plans。
- 大變更：跨 2 個以上子專案，或 tasks.md 超過 8 項。大變更才用 writing-plans。
- 小變更不呼叫 writing-plans、executing-plans、subagent-driven-development。
  照 tasks.md 逐項做，每項用 test-driven-development。
- 發現 delta 或 contracts 有錯：全部 task 停止並問我。不得自行 ruling。
- 不使用 using-git-worktrees，不建立 worktree。只 push 並開 PR，不做 local merge。

# 子專案
- 行為規格只寫在 openspec/specs/。介面以 contracts/ 為準。
- 子專案被 .gitignore 排除。搜尋程式碼時，path 必須指向 frontend_code/、backend_code/ 或 infra_iac/。
  從根目錄搜尋沒有結果，不代表不存在。
- git、測試、code review、finishing-a-development-branch 都在各 repo 的目錄內分別執行。
- 一個 workspace 同時只處理一個 change。平行的 change 用 bootstrap.sh 建立新的 workspace。
