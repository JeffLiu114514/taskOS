# 连接 Gmail / Connect Gmail

1. 打开 Control Center 的 Sources tab。
2. 选择 Gmail card，并在下方详情面板里管理连接状态。
3. 如果要连真实 Gmail，在 `Live Gmail OAuth` 区块填入 Google OAuth Client ID，按需填写 Client Secret 和 login hint，然后点 `Start OAuth`。
4. 打开 `Open Google Sign-In` 完成浏览器登录，回调页成功后回到 TaskOS，点 `Check OAuth Status` 或等待状态自动刷新。
5. 如果只是做本地演练，可以继续用 `Use Local Stub` / `Re-authenticate` 建立本地 placeholder 连接，再按需调整 include/exclude labels。
6. 需要更完整上下文时，打开 `Fetch thread context`。
7. 配置完成后，再决定是否启用来源和立即同步；live OAuth sync 会读取真实邮箱，local stub sync 会用 placeholder Gmail thread 演练 CanonicalInput 和 Inbox 审阅流程。

当前仓库同时保留了两条路径：真实 Gmail OAuth 走 localhost callback，token bundle 放在系统凭据库；本地 stub flow 继续保留给可重复测试和离线演练。
