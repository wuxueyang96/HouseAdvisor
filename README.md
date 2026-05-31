# HouseAdvisor — 买房决策量化评估工具

基于第一性原理的五维加权评分模型，输出从"强烈建议租房"到"强烈建议买房"的量化结论与风险提示。项目同时集成了本地房源样本估值能力，用手工维护的成交/挂牌数据校准目标房源合理价、趋势和出价策略。核心算法细节见 [design.md](design.md)。

## 特性

- **核心零三方依赖**：五维租买决策仅使用 Python 标准库
- **五维独立评分**：租售比、现金流刚性、折旧/持有、流动性、生活刚性
- **硬性否决规则**：触发任一红线自动降档
- **可调权重**：投资型/自住型可自定义
- **参数模拟器**：扫描持有年限或首付比例，观察总分变化
- **三种输入方式**：交互问答、JSON 文件、内置示例
- **本地市场估值**：读取手工维护的 CSV/Excel/YAML，输出合理价区间、趋势评分、出价建议、Markdown 报告和图表

## 安装

需要 Python 3.10+。下面示例使用 `python3`；如果你的系统中 `python` 已指向 Python 3.10+，也可以替换为 `python`。

```bash
python3 -m pip install -e .
```

或不安装直接运行：

```bash
python3 -m house_advisor --sample
```

如需使用本地市场估值能力，安装可选依赖：

```bash
python3 -m pip install -e ".[market]"
```

## 使用方式

### 跑设计文档中的示例案例

```bash
python3 -m house_advisor --sample
```

### 从 JSON 文件加载参数

```bash
python3 -m house_advisor --input examples/sample_case.json
```

### 交互式输入

```bash
python3 -m house_advisor --interactive
```

### 使用自定义权重

```bash
python3 -m house_advisor --input examples/sample_case.json --weights examples/investor_weights.json
```

### 参数模拟器

```bash
python3 -m house_advisor --input examples/sample_case.json --simulate holding_years
python3 -m house_advisor --input examples/sample_case.json --simulate down_payment_ratio
```

### 本地市场估值与出价分析

```bash
python3 -m house_advisor market-analyze \
  --listings examples/market_listings.csv \
  --communities examples/market_communities.csv \
  --weekly examples/market_weekly_tracking.csv \
  --monthly examples/market_monthly_market.csv \
  --target examples/market_target_property.yaml \
  --config examples/market_config.yaml \
  --date 2026-01-15 \
  --output output/market
```

该命令会生成 `report.md`、三份 JSON 结果和三张图表。市场估值只使用本地手工维护数据，不做爬虫。

### Streamlit 本地界面

```bash
python3 -m pip install -e ".[app]"
streamlit run house_advisor/market_app.py
```

## 输出示例

```
========== 买房决策量化报告 ==========

【房屋信息】总价 350 万，年租金 7.2 万，租售比 2.06%
【财务状况】月供 1.18 万，月收入 3.00 万，月供比 39.5%
【持有计划】拟住 8 年，楼龄 12 年，有电梯

【各维度评分】
1. 资金效率（租售比）:  47.8 分 🟡   （权重 25%）
2. 现金流安全  :  58.6 分 🟡   （权重 30%）
3. 折旧与期限  :  58.0 分 🟡   （权重 15%）
4. 流动性风险  :  70.0 分 🟢   （权重 10%）
5. 生活刚性    :  88.0 分 🟢   （权重 20%）

【综合得分】62.8 分 → 偏向买房
...
```

## 项目结构

```
house_advisor/
├── models.py          # 输入/输出 dataclass
├── preprocessing.py   # 派生指标（月供、租售比、折旧率等）
├── scoring.py         # 5 个维度的评分函数
├── decision.py        # 加权汇总 + 硬性否决
├── report.py          # 中文报告渲染
├── simulator.py       # 参数扫描
├── market_*.py        # 本地房源样本估值、趋势、出价、图表和 Streamlit UI
└── cli.py             # 统一命令行入口
examples/              # 五维决策示例 + 市场估值示例数据
tests/                 # pytest 单元测试
```

## 运行测试

```bash
python3 -m pip install -e ".[dev]"
pytest
```

## 算法说明

完整算法、维度权重、评分公式与硬性否决规则详见 [design.md](design.md)。

### 对设计文档的客观化改造

为了贯彻"基于第一性原理、只依赖可验证事实"的初衷，本实现对设计文档做了三处客观化调整。

#### 1. 硬性否决 #4：地段判断 → 租售比

设计文档第 178 行原文：

> 楼龄 > 30 年 且 无电梯 且 **不在核心地段（需用户勾选）**

"是否核心地段"是主观二元标签。本实现改为：

> 楼龄 > 30 年 且 无电梯 且 **租售比 < 2%**

地段需求最终会反映为租金水平。租金是市场用真金白银投出的票，比标签可信。当一套房子同时具备"物理老化"和"市场租金给不起"两个信号时，二手流动性几乎为零。

#### 2. 维度 5 稳定性需求：主观打分 → 客观家庭信号

设计文档第 151 行原文：

> **稳定性需求得分**（主观分 1-5 → 线性映射到 0-100：1=完全不在乎搬家，5=极度厌恶）

"1-5 分"本质是把用户的自我评价透传，并非真正的量化。本实现改为基于两个客观可数的家庭信号：

> 稳定性 = min(100, **(家庭人口 - 1) × 20** + **40 × 是否锁学区**)

| 家庭情况 | 稳定性得分 |
|----------|------------|
| 单身 | 0 |
| 夫妻 | 20 |
| 三口之家 | 40 |
| 三口之家 + 学龄孩子 | 80 |
| 四口之家 + 学龄孩子 | 100 |

理由：搬家成本与受影响的人数成正比，且"学龄期间换学区"是几乎不可承受的代价——这两个客观条件可以预测稳定性需求，无需用户给自己打分。

#### 3. 维度 5 通勤评分：相对节省 → 绝对阈值

设计文档第 153 行原文：

> **通勤时间节省收益**：`max(0, (原通勤 - 新通勤) / 60 × 100)`

这个公式的反直觉之处：如果你原本住公司楼下（原通勤 5 分钟），那么搬到 20 分钟通勤的房子也会拿 0 分——但 20 分钟通勤体感其实很舒服。本实现改为基于**新通勤的绝对值**：

| 新通勤时间 | 得分 | 依据 |
|-------------|------|------|
| ≤ 30 分钟 | 100 | 通勤研究普遍认为 30 分钟是"幸福阈值" |
| 30-90 分钟 | 100 → 0 线性 | 超过 30 分钟后体感递减 |
| ≥ 90 分钟 | 0 | 不可长期承受 |

理由：通勤体感是绝对的，不是相对的。"原通勤"这个字段因此也从输入中移除。
