# 单机运维与外部访问

本项目提供单机启动和反向代理配置示例。实际域名、HTTPS 证书、邮件验证和商业支付由部署者自行配置。所有命令在工程目录执行。`manage.sh` 会优先使用本目录的 `.venv`，请先安装 [README 中列出的依赖](../README.md#跑通第一笔模拟订单)。

## 从上一版升级

先确认旧服务的 `DB_PATH`。默认数据库是工程目录的 `data/app.db`，请不要把开发实例的模拟订单、管理员账号和测试兑换码直接用于公开环境。

```bash
# 如已使用自定义数据库路径，两条命令需使用相同的 DB_PATH
./manage.sh backup data/before-v2.db
./manage.sh upgrade
```

- `backup` 使用 SQLite 在线备份 API，保留已提交的 WAL 数据。创建仅当前账号可读写的文件，拒绝覆盖已有目标并执行 `integrity_check`。备份目录须事先存在。命令不会先执行升级。
- 启动服务和运行管理命令时会自动初始化所需表。v2 迁移保留原有用户、密码、订单、额度和历史，增添兑换码相关表及索引。早期预览版缺少 `jobs.plan` 时会补列。兼容原先未设置 `user_version` 的数据库，拒绝打开更高版本。建议维护窗口内暂停旧服务后再升级。
- 需要回退时，先停服务并保留现有数据库、`-wal` 和 `-shm`。把备份复制到新的独立路径，以该路径作为 `DB_PATH` 启动与备份匹配的版本。不要把备份覆盖到仍有活动连接或残余 WAL 的路径。
- 备份包含用户信息、密码摘要和有效会话摘要。定期复制到加密存储，限制读取范围并测试还原。**恢复历史备份会回滚兑换记录**，重新对外开放前请核对备份时点之后的兑换码、订单和用户状态。

## 账户与权限

```bash
./manage.sh create-admin owner@example.org
./manage.sh create-user member@example.org
./manage.sh password member@example.org
./manage.sh admin member@example.org
./manage.sh user member@example.org
```

上述命令各自独立。新建和重设密码需要在终端两次输入密码，密码不会作为命令行参数。已有同名用户时创建操作会中止。`admin`、`user` 仅变更已存在账号的角色，先核实归属再提升权限。角色变更和本地重设密码会撤销该账号全部会话。

用户可点击工作台右上角的锁形图标，查看账号编号、有效会话数和本会话到期时间，退出其他会话或更换密码。网页改密会验证当前密码，再撤销旧会话并为当前浏览器发放新会话。管理员停用账号时同步撤销其所有会话，重新启用后须登录。

## 外部访问示例

建议在独立数据目录部署，关闭自助注册，管理员按需创建账号。准备好自己管理的域名和反向代理后，参考以下文件。

| 文件 | 用途 |
| --- | --- |
| [public.env.example](../deploy/public.env.example) | 公开环境变量。替换域名，保留关闭注册和沙盒的设置 |
| [Caddyfile](../deploy/Caddyfile) | Caddy 2 反代示例。将域名替换为和 `APP_ORIGIN` 一致的实际主机，服务端口保持仅监听回环地址 |
| [foldnote.service](../deploy/foldnote.service) | systemd 服务示例。使用独立低权限用户，程序目录只读，可写状态目录为 `/var/lib/foldnote` |

1. 创建非登录的 `foldnote` 用户与用户组，将工程安装到 `/opt/foldnote`。在此目录创建 Python 3.12 虚拟环境并预装依赖。运行用户需要读取源码、遍历项目目录、执行 `run.sh` 和 `manage.sh` 的权限。不要授予修改源码的权限。
2. 把配置样例复制到 `/etc/foldnote.env`，设置为仅允许管理员读取。填入实际 `APP_ORIGIN=https://你的域名`，不含路径或尾斜杠。systemd 从该文件载入配置。
3. 审阅并安装单元文件。首次启动会建立 `/var/lib/foldnote/app.db`。在应用服务所在机器访问 `http://127.0.0.1:3002/health` 验证。使用相同用户和数据路径执行管理命令，例如 `sudo -u foldnote env DB_PATH=/var/lib/foldnote/app.db /opt/foldnote/manage.sh create-admin owner@example.org`。
4. 先校验 Caddy 配置，再按实际部署方式载入。示例采用独立域名和默认 HTTPS 端口。公网只需反向代理端口，不要直接暴露 3002。部署在企业网关之后时，保留外部 Host 和 Origin，确保 POST 请求保留 Content-Length。
5. 以 HTTPS 地址检查登录、`/api/config`、`/robots.txt` 与 `/sitemap.xml`。确认 `public=true`、`sandbox=false`、`registration=false`，并用测试账号跑通一次[兑换流程](vouchers.md)。

### 保护范围

- `DEPLOYMENT=public` 要求 HTTPS 来源，强制禁用沙盒，默认关闭自助注册。若环境仍包含 `BILLING_MODE=sandbox` 或非空 `SANDBOX_WEBHOOK_SECRET`，应用会拒绝启动。除 `/health` 外均核对 Host。启用 Secure Cookie 和一年 HSTS，需保持 HTTPS 可用。
- 应用默认不信任转发头。经单一反向代理访问时，登录的来源 IP 限流会共享同一个代理地址。请在受信网关实现真实来源限流，避免直接采信客户端提供的转发头。`run.sh` 默认关闭服务访问日志，网关也应避免记录查询、会话和原文。
- 自助注册目前没有邮箱所有权验证。无需开放自助注册时始终使用 `REGISTRATION_MODE=closed`。恢复密码需管理员在核验身份后使用本地命令。正式商用前仍需评估身份验证、备份策略、数据处理授权、容量和监控。
- 配置模板未连接公网、未申请证书、未写入宿主机配置。沙盒不处理真实款项。使用远程 AI 前应审阅供应方的数据保留和计费策略，另行设置成本上限。
