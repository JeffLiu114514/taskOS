# 连接 Gmail / Connect Gmail

1. 打开 Control Center 的 Sources tab。
2. 选择 Gmail card，并在下方详情面板里管理连接状态。
3. 用 `Connect` 或 `Re-authenticate` 建立本地 placeholder 连接，再按需调整 include/exclude labels。
4. 需要更完整上下文时，打开 `Fetch thread context`。
5. 配置完成后，再决定是否启用来源和立即同步；当前本地 stub sync 会把 placeholder Gmail thread 落成 CanonicalInput，并在开启自动草稿时送进 Inbox。

当前仓库还没有接入真实 Gmail OAuth；现在的 `Connect` 和 `Sync now` 仍使用本地 stub 数据来演练设置、日志和 Inbox 审阅流程。
