# 连接 Google Calendar / Connect Google Calendar

1. 打开 Control Center 的 Sources tab。
2. 选择 Google Calendar card，并在下方详情面板里管理连接状态。
3. 如果要连真实 Google Calendar，在 `Live Google Calendar OAuth` 区块填入 Google OAuth Client ID，按需填写 Client Secret 和 login hint，然后点 `Start OAuth`。
4. 打开 `Open Google Sign-In` 完成浏览器登录，回调页成功后回到 TaskOS，点 `Check OAuth Status` 或等待状态自动刷新。
5. 连接成功后，确认 `Read calendars` 与 `Default write calendar`，必要时参考卡片里返回的 `Available calendars`。
6. 保持自动导入和发布确认相关设置在保守默认值，再继续后续流程。
7. 如果只是做本地演练或离线调试，仍可继续用 `Use Local Stub` / `Re-authenticate` 保留本地占位连接路径。

当前仓库同时保留两条路径：真实 Google Calendar OAuth 走 localhost callback，并把 token bundle 放进系统钥匙串；local stub flow 继续保留给可重复测试和离线演练。真实 OAuth sync 会读取选定日历，publish 会写入选定的写入日历。
