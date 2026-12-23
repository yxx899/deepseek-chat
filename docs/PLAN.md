# DeepSeek 聊天页面 - 开发计划

## 分支策略（Gitflow）
- `main`：受保护，仅通过 PR 合并
- `dev`：日常集成分支
- `feature/*`：功能开发分支，完成后合并回 `dev`

## 开发顺序
1. 初始化前后端项目与环境变量（FastAPI + Vue3）
2. 后端会话管理与 SSE 对话
3. Vue3 聊天布局、Markdown、开关与模型切换
4. Docker / Compose 编排（前端 + 后端）
5. 联调验收


## 验收点
- 流式输出无卡死、无控制台报错
- 深度思考与联网搜索可开关
- 会话增删改查可用
- Flash / V4 Pro 可切换
aaaa