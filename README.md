# 叠笺 Foldnote

[正式版本](https://github.com/agtaguero/Foldnote/releases) · [更新日志](CHANGELOG.md) · [开发指南](docs/DEVELOPMENT.md) · [路线图](docs/ROADMAP.md) · [CI](https://github.com/agtaguero/Foldnote/actions/workflows/ci.yml)

一套 Linux 上可直接运行的单机 SaaS 脚手架。示例业务把会议笔记整理为纪要、待办或跟进邮件。FastAPI 提供 JSON API，SQLite 保存账号、套餐、额度、兑换码、历史和订单。前端使用原生 HTML、CSS 与 JavaScript，无需 Node 或外部 CDN。公开页支持中文与英文，工作台和后台使用中文。

![叠笺首页](docs/landing.png)

[夜蓝首页](docs/night.png) · [手机预览](docs/mobile.png) · [工作台预览](docs/workspace.png) · [兑换码后台预览](docs/vouchers.png)

**从 1.0.0 升级到 1.1.0** 时，请在首次启动前按[升级与备份说明](docs/operations.md)备份原库。1.1.0 会把 SQLite 结构升级到 v2，加入一次性兑换码和账号安全管理功能。新安装可直接运行。

[一次性兑换码与接口](docs/vouchers.md) · [账号、备份、升级与外部访问](docs/operations.md)

## 跑通第一笔模拟订单

使用 Python 3.12、Bash 和带 venv 的 Linux 环境。以下命令都在本目录执行。

可以克隆 `https://github.com/agtaguero/Foldnote.git`，或从 [Releases](https://github.com/agtaguero/Foldnote/releases) 下载同一版本的 `Foldnote-1.1.0-source.zip` 和 `SHA256SUMS`。在下载目录运行 `sha256sum -c SHA256SUMS`，校验通过后解压，进入包含 `run.sh` 的目录。

```bash
chmod +x run.sh manage.sh
./run.sh
```

默认监听 [127.0.0.1:3002](http://127.0.0.1:3002)，[英文落地页](http://127.0.0.1:3002/?lang=en) 可在未登录时查看。服务优先使用本目录的 `.venv`，没有时尝试系统 Python。缺少依赖会自动创建虚拟环境并从 pip 安装，需要能访问软件源。要固定依赖，先执行下面三行。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./run.sh
```

1. 点击“免费开始”，用测试邮箱和 10 至 128 字符的独立密码注册。没有预置账号，不会发送邮件。
2. 在“整理会议”填入示例，选择输出格式并点击“开始整理”。成功后免费额度从 10 变成 9，可复制、导出 TXT 或在历史里删除结果。
3. 打开“套餐与订单”，选择“模拟开通专业版”，再确认模拟支付。余额变为 300 次。取消、超时和重复确认均不重复发放。
4. 如需查看后台，先注册单独的管理账号并确认归属，再在同一环境执行 `python3 manage.py admin 你的邮箱`。角色变更会撤销该账号现有会话。重新登录后进入“管理后台”查看累计指标、近 7 个 UTC 日用量、用户搜索、停用、赠额和操作日志。使用 `python3 manage.py user 你的邮箱` 降级。管理员不能通过网页变更其他管理员。

**支付完全模拟。** 页面中的 ¥29 是测试套餐标价。系统没有接入收单机构，不收集卡号，不发起扣款，不自动续费。沙盒中任何用户均可自行开通，对外部署请按[运维说明](docs/operations.md)启用 `DEPLOYMENT=public`，关闭沙盒和自助注册。

## 离线签发与兑换

1. 服务启动后，在相同工程目录另开终端执行 `./manage.sh create-admin owner@example.org`，按提示设置密码。普通测试用户可以通过注册创建，也可使用 `./manage.sh create-user member@example.org`。
2. 管理员登录后进入“管理后台 → 管理兑换码 → 批量签发”。每批可生成 1 至 100 张码，指定 1 至 365 天的兑换有效期。可发放每张 1 至 1000 次赠送额度，或一期 30 天专业版。
3. **在首次生成的弹窗下载完整 CSV。** 窗口关闭后无法找回明文。历史查询和后续导出均只显示尾号和内部记录编号。
4. 用户在“套餐与订单”粘贴兑换码，确认权益和账号后兑换。赠送额度跨期保留。专业版码启用时取消待确认的模拟订单。当前已是专业版时会拒绝再次开通，兑换码保持可用直至到期。
5. 后台可按批次搜索、筛选状态、撤销单张或整批剩余可用码、导出脱敏报表。已兑换的权益不受撤销影响。兑换和签发支持幂等重试，完整接口和并发规则见[兑换码说明](docs/vouchers.md)。

用户还可以通过右上角的锁形图标更改密码、查看会话数量、退出其他会话。管理员可使用 `./manage.sh password 用户邮箱` 为已核实身份的用户重设密码。

## 两套落地页与基础 SEO

默认使用浅色纸笺。未登录时访问 [夜蓝版](http://127.0.0.1:3002/?theme=night) 或 [英文夜蓝版](http://127.0.0.1:3002/?theme=night&lang=en)，也可以通过页脚切换。用 `LANDING_THEME=night ./run.sh` 将站点默认设为深色。URL 上的 `?theme=paper` 可临时切回纸笺。两套风格共享价格和功能，工作台统一使用浅色界面。

`kit/index.html` 由服务端填入中英文标题、简介、基础正文、Open Graph、规范链接和 hreflang。主题预览共享同语言的规范地址。公开部署时将 `APP_ORIGIN` 设为真实域名并检查 `/robots.txt`、`/sitemap.xml`，否则规范地址使用本地回环地址。修改产品名称时同步更新 `kit/app.py` 的 `index` 和前端文案。

## 运行和配置

`run.sh` 不隐式加载 `.env`。若使用配置文件，先复制 `.env.example` 为 `.env` 并编辑。仅加载自己审核过的 shell 配置文件。

```bash
set -a
. ./.env
set +a
./run.sh
```

| 环境变量 | 默认值 | 作用 |
| --- | --- | --- |
| `DEPLOYMENT` | `local` | 设为 `public` 时要求 HTTPS 来源并关闭支付沙盒 |
| `REGISTRATION_MODE` | 本机 `open`，公开 `closed` | `closed` 关闭自助注册，管理员通过本地命令开户 |
| `HOST`、`PORT` | `127.0.0.1`、`3002` | 服务监听地址 |
| `DB_PATH` | `data/app.db` | SQLite 文件，启动时自动建表。管理命令需读取同一个路径 |
| `APP_ORIGIN` | 空 | 开发时按请求解析来源，反代时显式指定公网来源，如 `https://notes.example.org`，不带末尾斜杠。HTTPS 来源开启 Secure Cookie |
| `LANDING_THEME` | `paper` | 公开页面可选 `paper` 或 `night` |
| `BILLING_MODE` | 本机 `sandbox`，公开 `disabled` | `sandbox` 开放模拟下单、确认和验签回调，`disabled` 关闭 |
| `SANDBOX_WEBHOOK_SECRET` | 空 | 至少 32 个字符才启用测试回调，建议随机生成并限制权限 |
| `AI_URL` | 空 | 留空使用本地关键词规则。远程时填写可信服务完整 HTTPS 地址，包含 Chat Completions 路径 |
| `AI_KEY`、`AI_MODEL` | 空 | 远程模型密钥与模型标识，配置远程模式时必填 |

**数据边界。** 默认规则只在本机服务器运行。它依照“负责”“提交”“待确认”等词语分类，对复杂语境和否定句可能误判。示例不会单独保存输入全文，但首行前 40 字和输出会进入 SQLite，可能含原文片段。历史展示最近 50 条。删除会清空该条标题和结果，保留无正文的用量记录。备份与 SQLite 日志可能留有旧数据。请使用测试材料。

**远程模型。** `kit/writer.py` 的 `compose` 发送标准 `messages` 和 Bearer 凭据，读取 `choices[0].message.content`。服务异常时撤销扣减，不自动切换模型。开启前先确认服务提供方的数据处理规则及费用，限制开放注册并关闭沙盒订阅。当前远程适配器只用模拟响应验证，未调用付费服务。

### Docker

```bash
docker build -t foldnote:local .
docker run -d --name foldnote -p 127.0.0.1:3002:3002 \
  -v foldnote-data:/app/data foldnote:local
curl -fsS http://127.0.0.1:3002/health
docker exec -it foldnote ./manage.sh create-admin owner@example.org
```

容器内以 UID 10001 运行，命名卷持久化数据。已有目录做绑定挂载时，需要给该 UID 写权限。容器默认监听 `0.0.0.0:3002`，如传入配置文件请避免用示例中的 `HOST=127.0.0.1` 覆盖容器设置。不要同时运行两个占用相同宿主机端口的实例。

## 复用脚手架

| 目标 | 修改位置 |
| --- | --- |
| 修改产品文案、品牌、页面和样式 | `web/app.js` 的 `landing`、`editor`、`modes`，`kit/index.html`、`web/style.css`、`web/mark.svg` |
| 替换业务逻辑 | `kit/writer.py` 的 `Generation`、`INSTRUCTIONS`、`offline`、`compose`，保留请求去重、额度预留与失败补偿 |
| 调整套餐与周期 | `kit/storage.py` 的 `PLANS`、`PERIOD` 及前端相关文案。金额单位为分，周期为滚动 30 天 |
| 登录、权限和管理操作 | `kit/auth.py`、`kit/admin.py`、`manage.py` |
| 兑换码、签发和报表 | `kit/vouchers.py`、`web/entitlements.js`。`kit/storage.py` 中的 `activate_pro` 复用沙盒订单的权益逻辑 |
| 订单和模拟验签 | `kit/billing.py`。真实收单需另建适配器并移除客户端确认权限 |
| 表结构与统一安全策略 | `kit/schema.sql`、`kit/storage.py`、`kit/app.py`、`kit/config.py`。当前 v2 结构自动兼容原始版本 |

套餐规则为免费版每期 10 次，专业版每期 300 次。开通替换当前套餐和剩余额度，30 天后恢复免费版。赠送次数跨期保留，优先扣当期额度。`BEGIN IMMEDIATE` 事务内预留一次额度，模型执行在事务外。生成失败退还原来源额度，旧套餐过期后不会把额度退到新套餐。超过 180 秒仍运行的任务会在启动、访问历史或再次生成时回收。

### API 约定

写接口使用 `Content-Type: application/json`，请求体不超过 64 KB，空参数传 `{}`。浏览器请求带 `X-App-Request: foldnote`。注册或登录返回会话 Cookie 和 `csrf` 值，后续登录态写请求把该值放在 `X-CSRF-Token`。前端 `api()` 已处理这些细节。

| 方法与路径 | 用途 |
| --- | --- |
| `GET /health`、`GET /api/config` | 探活、公开套餐与模式 |
| `POST /api/register`、`POST /api/login` | 接收 `email`、`password` |
| `GET /api/me`、`POST /api/logout` | 获取当前用户及令牌、注销 |
| `GET /api/account/security`、`POST /api/account/revoke-others` | 查看会话数和到期时间，退出其他会话 |
| `POST /api/account/password` | `current_password` 和 `new_password`，成功后使用新会话及返回的新 CSRF 令牌 |
| `POST /api/billing/vouchers/preview`、`POST /api/billing/vouchers/redeem` | 传入 `code` 核对权益或正式兑换。签发、查询、撤销及报表详见[兑换 API](docs/vouchers.md#接口) |
| `POST /api/generate` | `text` 6 至 6000 字符，`mode` 为 `minutes`、`tasks` 或 `email`，`request_id` 为 16 至 80 位字母、数字、下划线或短横线，同一用户同一标识重试不重复扣费 |
| `GET /api/history`、`POST /api/history/{id}/delete` | 查询本人历史、清空指定记录 |
| `GET /api/billing/orders`、`POST /api/billing/orders` | 查询本人最近 30 笔订单、创建或复用 15 分钟内待确认的订单 |
| `POST /api/billing/orders/{id}/confirm`、`POST /api/billing/orders/{id}/cancel` | 沙盒确认或取消 |
| `GET /api/admin/summary?search=&page=1` | 后台统计与每页 20 个用户 |
| `POST /api/admin/users/{id}` | `action` 为 `enable`、`disable` 或 `grant`，赠送时附带 `amount`，限 1 至 1000 |

独立测试回调 `POST /api/billing/sandbox-hook` 只供服务端测试，不使用登录 Cookie。将十位 Unix 秒时间戳、一个英文句点、未重新序列化的原始 JSON 请求体拼接，以 `SANDBOX_WEBHOOK_SECRET` 为密钥计算 HMAC-SHA256 小写十六进制摘要，分别传 `X-Timestamp`、`X-Signature`。接受 300 秒内的时间戳，验证订单状态、金额、币种和事件编号。可运行示例见 `tests/test_app.py` 中的 `test_private_hook`。

```json
{"event_id":"example_1","order_id":"0123456789abcdef01234567","amount":2900,"currency":"CNY","status":"paid"}
```

## 验证

在已安装应用依赖的 Python 3.12 环境执行。使用 `.venv` 时，可先执行 `source .venv/bin/activate`。自动测试使用独立临时 SQLite，覆盖会话、权限、并发余额、隔离、补偿、套餐过期、模拟验签、远程模型模拟响应、发码去重、并发兑换、撤销、已付款与兑换互斥、旧库升级及备份。

```bash
python3 -m unittest discover -v
```

完整界面验收会自动启动随机回环端口的临时实例、创建测试账号、禁用远程 AI 并在退出后删除测试库。需要额外安装 Playwright 与 Chromium。已有可用的 Chromium 可跳过浏览器安装步骤。

```bash
python3 -m pip install playwright
python3 -m playwright install chromium
python3 tests/browser_regression.py
```

测试覆盖两套首页、语言切换、注册、会议整理、历史删除、模拟订单、管理后台批量签发与 CSV 导出、手机端确认兑换、管理员撤销、密码变更和重新登录。`--screenshots` 参数会更新 `docs/vouchers.png`。

## 公开部署前

- 配置 HTTPS、可信主机、`APP_ORIGIN` 及入口限流。默认不信任代理转发头，反向代理后的 IP 限流会共用代理地址。会话有效期 7 天，数据库只存令牌摘要，密码使用随机盐和 scrypt。
- 当前没有邮箱所有权验证、自助找回密码、多因素认证或外部风控。核验用户身份后再提升角色。外部开放前补齐验证、注册防滥用和隐私策略。
- 真实计费需按所选平台实现服务端下单、平台验签、商户与交易校验、退款、对账和订阅生命周期。当前沙盒协议仅供本地联调。
- SQLite 适用于单机。用 SQLite 备份 API 定期备份并测试还原，限制数据目录权限。多实例部署前更换共享数据库、限流和后台任务机制。

## 项目维护

[开发指南](docs/DEVELOPMENT.md) · [路线图](docs/ROADMAP.md) · [贡献流程](CONTRIBUTING.md) · [安全反馈](SECURITY.md) · [发布流程](docs/RELEASING.md) · [更新日志](CHANGELOG.md)
