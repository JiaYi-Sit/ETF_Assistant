# ETF Assistant

一个基于 Streamlit 的 ETF 投资辅助 demo。项目会结合本地 ETF 样本、iFinD 行情缓存和规则评分，帮助用户完成 ETF 领域推荐、候选比较、单只 ETF 质量评估和投资前自查。

> 本项目仅用于学习、研究和决策辅助，不构成任何投资建议。

## 功能概览

- 根据用户风险偏好、投资期限、目标和金额推荐 ETF 配置领域。
- 对不同 ETF 赛道进行排序和解释。
- 对候选 ETF 做指标对比，包括收益、回撤、波动、规模、费率和流动性等。
- 支持从 iFinD 拉取行情，并优先读取本地缓存以减少接口调用。
- 可选接入 DeepSeek，用于生成更自然的中文解释文案。

## 项目结构

```text
.
+-- app.py                    # Streamlit 主应用
+-- expand_etf_universe.py    # 扩展 ETF 样本池并刷新行情缓存
+-- ifind_setup_check.py      # iFinD 登录和 SDK 环境检查
+-- requirements.txt          # Python 依赖
+-- .env.example              # 环境变量示例，不包含真实密钥
+-- README_IFIND.md           # iFinD 相关详细说明
+-- 上证ETF(1).xlsx           # 本地 ETF 样本文件
+-- data/cache/               # 本地缓存数据
```

## 环境要求

- Python 3.8+
- 可选：同花顺 iFinD 账号和 `iFinDAPI`
- 可选：DeepSeek API Key

安装依赖：

```powershell
python -m pip install -r requirements.txt
```

## 环境变量

复制 `.env.example` 作为参考，不要把真实 `.env` 提交到 Git。

iFinD 账号用于拉取行情：

```powershell
$env:IFIND_USERNAME="你的iFinD账号"
$env:IFIND_PASSWORD="你的iFinD密码"
```

DeepSeek 是可选能力，只用于润色解释文案；未设置时应用会使用本地规则模板：

```powershell
$env:DEEPSEEK_API_KEY="你的DeepSeek API Key"
$env:DEEPSEEK_BASE_URL="https://api.deepseek.com"
$env:DEEPSEEK_MODEL="deepseek-v4-flash"
```

## 快速启动

检查 iFinD 环境，只有需要联网拉取行情时才必须成功：

```powershell
python .\ifind_setup_check.py
```

启动 Streamlit 应用：

```powershell
streamlit run .\app.py --browser.gatherUsageStats false
```

默认访问地址通常是：

```text
http://localhost:8501
```

## 数据和缓存

应用会优先读取 `data/cache/` 下的缓存文件：

- `etf_sample_profile.csv`
- `etf_sample_prices.csv`
- `etf_universe_expanded.csv`

如果没有 iFinD 账号，demo 仍可基于本地 Excel 样本和已有缓存运行。需要刷新行情时，先设置 `IFIND_USERNAME` 和 `IFIND_PASSWORD`，然后在页面侧边栏点击“重新拉取 iFinD 行情”。

如需扩展 ETF 样本池：

```powershell
python .\expand_etf_universe.py
```

## 协作约定

- 不要提交真实 `.env`、账号、密码、API Key 或其他凭据。
- 代码变更尽量保持小而清晰，优先沿用现有 Streamlit 和 pandas 写法。
- 行情缓存可以用于 demo，但如果分析结果异常，先确认缓存是否过期。
- 涉及排序、评分、解释逻辑的变更，应说明指标口径和调整原因。

## 常见问题

`No module named 'iFinDPy'`

```powershell
python -m pip install iFinDAPI
```

`未设置 IFIND_USERNAME 或 IFIND_PASSWORD`

当前终端没有设置 iFinD 环境变量。按上文设置后，重新运行检查脚本或重启 Streamlit。

DeepSeek 没有生效

确认当前终端设置了 `DEEPSEEK_API_KEY`。如果未设置，应用会自动回退到本地规则模板。
