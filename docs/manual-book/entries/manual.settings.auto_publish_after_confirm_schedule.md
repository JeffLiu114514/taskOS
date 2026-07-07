# 确认并安排后自动发布 / Auto Publish After Confirm and Schedule

1. 连接 Google Calendar。
2. 保留 `automation.ask_before_calendar_publish` 开启。
3. 先观察 publish confirmation 流程是否符合预期。

真实 Google Calendar OAuth 已接入后，这一条会在每次 publish 前保留显式确认；如果当前来源仍是 local stub，则确认后只记录本地占位发布状态，不会写入外部日历。
