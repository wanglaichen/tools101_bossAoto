# BOSS 岗位数据助手

这是一个给求职者自用的本地岗位信息整理工具。它通过半自动浏览器方式读取你已经能看到的 BOSS 搜索结果页，把岗位信息保存到 MySQL，并按每日快照统计岗位活跃度。

## 功能

- 配置采集任务：关键词、地区、薪资、经验、学历、BOSS 搜索结果 URL
- 半自动采集：打开浏览器，你手动登录和处理验证码，程序读取列表页
- MySQL 入库：公司、岗位、每日快照、采集记录、投递状态
- 统计页面：岗位总数、今日新增、今日出现、本周出现、本周刷新统计
- 岗位列表：筛选公司/岗位/城市/投递状态，维护备注
- 导出 CSV：Excel 可以直接打开

## 合规边界

本工具只做个人求职辅助用途，设计上保留人工登录和验证码处理，不包含代理池、绕验证码、接口逆向、隐藏自动化特征、批量账号等能力。

建议低频使用，例如每天采集一次，每个任务采集前几页。不要采集聊天、手机号、微信、简历、求职者信息等隐私数据。

## 环境要求

- Python 3.11+
- MySQL 8.x 或兼容版本
- Windows 上建议使用 Microsoft Edge，`.env` 默认 `BROWSER_CHANNEL=msedge`

## 安装

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

如果本机没有 Edge 或 Chrome，可安装 Playwright 自带浏览器：

```powershell
python -m playwright install chromium
```

然后把 `.env` 里的 MySQL 配置改成你的连接信息：

```env
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your_password
MYSQL_DATABASE=boss_jobs
```

如果你想直接使用完整连接串，也可以设置：

```env
DATABASE_URL=mysql+pymysql://user:password@127.0.0.1:3306/boss_jobs?charset=utf8mb4
```

## 初始化数据库

```powershell
python -m boss_collector.init_db
```

数据库不存在时会自动创建 `MYSQL_DATABASE` 指定的库，并创建业务表。

## 启动页面

```powershell
python -m boss_collector.web
```

默认地址：

```text
http://127.0.0.1:8787
```

可在 `.env` 修改：

```env
APP_HOST=127.0.0.1
APP_PORT=8787
```

## 添加采集任务

1. 用浏览器打开 BOSS。
2. 手动搜索岗位，设置城市、薪资、经验、学历等筛选条件。
3. 复制当前搜索结果页 URL。
4. 打开本工具的“采集任务”页面。
5. 填写任务名、关键词、地区、薪资范围，并粘贴搜索 URL。
6. 保存任务。

推荐先把“采集页数”设为 3-5 页，确认数据正常后再调整。

## 执行采集

### 方式一：命令行采集，推荐

```powershell
python -m boss_collector.collect --task-id 1
```

程序会打开浏览器。你在浏览器里完成登录、验证码或页面确认后，回到终端按 Enter，程序开始读取列表并入库。

采集所有启用任务：

```powershell
python -m boss_collector.collect --all
```

### 方式二：页面按钮采集

在“采集任务”页面点击“采集”。浏览器会打开，程序按 `.env` 里的 `COLLECTOR_LOGIN_WAIT_SECONDS` 等待你处理登录或验证码，然后继续采集。

页面按钮适合已经登录过、浏览器资料目录里有登录状态的情况。首次使用建议走命令行。

## 每日统计逻辑

每次采集都会写入一批 `job_snapshots`。

统计页面里的“本周刷新统计”包含：

- 快照次数：本周该岗位被采集到的次数
- 出现天数：本周该岗位在多少个自然日出现
- 发布时间变化：列表里发布时间文本出现过多少种

如果平台页面没有明确的刷新时间，工具不会伪造刷新时间，只基于你每日采集到的快照做统计。

## 定时采集

可以用 Windows 任务计划程序每天运行：

```powershell
E:\Byb_pro\git_pro\tools101bossAoto\.venv\Scripts\python.exe -m boss_collector.collect --all --no-prompt
```

注意：`--no-prompt` 会按 `.env` 的 `COLLECTOR_LOGIN_WAIT_SECONDS` 等待，不会在终端要求按 Enter。遇到验证码时仍需要你人工处理。

## 数据表

- `search_tasks`：采集任务
- `companies`：公司
- `jobs`：岗位主表
- `job_snapshots`：每次采集的岗位快照
- `collection_runs`：采集运行记录
- `applications`：投递状态和备注

## 常见问题

### 识别不到岗位

先确认浏览器里显示的是岗位搜索结果页，不是登录页、验证码页或空结果页。BOSS 页面结构变化时，可能需要调整 `boss_collector/collect.py` 里的选择器。

### 浏览器打不开

默认使用 Edge：

```env
BROWSER_CHANNEL=msedge
```

如果你想用 Chrome：

```env
BROWSER_CHANNEL=chrome
```

如果使用 Playwright 自带浏览器，把该项留空：

```env
BROWSER_CHANNEL=
```

并执行：

```powershell
python -m playwright install chromium
```

### MySQL 连接失败

检查 `.env` 的账号、密码、端口和库名。`MYSQL_DATABASE` 只能包含字母、数字和下划线。
