# 选择模型预设 / Choose a Model Preset

默认情况下，TaskOS 继续使用 mock extraction，这样即使本地没有模型运行时也能完成 MVP 流程。

进入 `Control Center > Models` 后，可以先决定两件事：

1. `active preset`：决定每个阶段默认应该使用哪类模型。
2. `provider backend`：决定新的分析任务继续走 mock，还是切到本地 Ollama。

如果你选择 `Manual` preset，页面会显示四个阶段模型：

- Candidate Detection
- Work Item Extraction
- Rule Compiler
- Schedule Explanation

把这些值改成你本机 Ollama 已安装的模型名后，再使用 `检查连接 / Check connection` 验证 Ollama 地址是否可达。

只有当 Ollama 连通且 provider backend 已切到 `ollama` 时，新的草稿分析请求才会真正调用本地模型；否则系统仍保守地停留在 mock 路径。
