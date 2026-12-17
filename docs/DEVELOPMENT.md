# 叠笺开发指南

## 启动隔离实例

在仓库根目录用 Python 3.12 创建虚拟环境。以下设置只用于本机调试，使用新建的临时数据库并关闭远程模型。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export DB_PATH="$(mktemp -d)/app.db"
export DEPLOYMENT=local REGISTRATION_MODE=open BILLING_MODE=sandbox
export APP_ORIGIN='' AI_URL='' SANDBOX_WEBHOOK_SECRET=''
HOST=127.0.0.1 PORT=3002 ./run.sh
```

访问 [健康检查](http://127.0.0.1:3002/health) 后按 [README](../README.md) 跑通模拟订单。另开终端执行管理命令时需使用同一 `DB_PATH`。升级已有实例前先阅读[备份与回退说明](operations.md)。

## 修改业务

| 修改范围 | 入口与验证重点 |
| --- | --- |
| 会话与权限 | `kit/app.py`、`kit/auth.py`、`kit/admin.py`。检查跨账号访问、CSRF 和角色变更后的会话失效 |
| 会议整理 | `kit/writer.py`。同一请求重试只扣一次，模型失败时只退回原额度来源 |
| 套餐和兑换 | `kit/storage.py`、`kit/billing.py`、`kit/vouchers.py`。并发确认订单和兑换专业版时只能有一方开通，见[兑换规则](vouchers.md) |
| 持久化 | 同步修改 `kit/schema.sql` 与 `kit/storage.py` 的 `init`，用旧库副本验证迁移、重复启动和备份 |
| 前端 | `kit/index.html` 和 `web/`。同时检查桌面和手机布局，避免将兑换码明文写入历史报表 |

## 验证与发布

```bash
python -B -m unittest discover -s tests -v
# 可选端到端回归，单独安装浏览器依赖
python -m pip install playwright
python -m playwright install chromium
python -B tests/browser_regression.py
```

回归脚本自动启动临时服务并调用基础界面测试。不要让独立的 `browser_smoke.py` 指向真实服务。提交前检查差异，排除数据库、环境变量、兑换码 CSV 和真实会议内容。

从 `main` 建立短期功能或修复分支并通过拉取请求合并。[CI](../.github/workflows/ci.yml) 检查 Shell 和 JavaScript 语法，在 Python 3.12 上运行离线测试，通过后用 `git archive` 打包当前提交并校验 ZIP。浏览器回归单独执行。

发布前更新根目录 `VERSION`、[更新日志](../CHANGELOG.md)及[路线图](ROADMAP.md)，检查标签名与 `v` 加版本号一致。正式版在 [Releases](https://github.com/agtaguero/Foldnote/releases) 保留对应源码包和校验清单。修复已发布版本时递增版本号，保留旧标签。
