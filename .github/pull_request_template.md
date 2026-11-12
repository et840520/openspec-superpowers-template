## Change

- change 名稱：
- PR 類型：<!-- proposal / 最後一個 PR（e2e、tasks、archive）/ 修改 delta / 只修正 contracts / 其他 -->
- proposal 連結（commit permalink）：<!-- proposal PR 本身不需要填 -->
- contracts_tag：

## 分流

- 類別：<!-- 行為變更 / 修 bug 且 spec 已寫明 / 純重構 / 套件升級、效能、安全性、設定值 / 只修正 contracts / 文件 -->
- 理由：
- 外部可觀察的差異：<!-- 沒有就寫「無」 -->

## 合併順序

<!-- 例如：contracts tag → backend → frontend → infra → 本 PR -->

## 檢查

- [ ] `python3 tools/check_overlap.py` 的結果已貼在下方，重疊已說明
- [ ] `openspec validate --all --strict` 通過
- [ ] （最後一個 PR）`tools/check_scenarios.py <change>` 通過
- [ ] （最後一個 PR）子專案的 PR 已全部合併，`tasks.md` 全部勾選，已執行 archive
