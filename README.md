# 练桨 · 室内划船教室拉桨节拍诊断

松湄社区划船教室有两组匿名练习班。教练以前按模拟测力和滑座位置抄写动作段，漏掉一个时间点就可能把未传完的段当成抢拍，动作相近的片段难以按整圈比较，补练卡也缺少签收记录。练桨接收合成练习波形，按圈区分回位时间过短、正常划程和未完成划程，再把补练卡交给另一位教练签收。接口记录组号和台架数值，没有参与者身份字段。

## 启动

```sh
cp .env.example .env
docker compose up -d --build --wait
curl -fsS http://127.0.0.1:18472/health
docker compose exec -T backend python -m scripts.seed_demo
```

HTTP 网关、直连 API、数据库宿主端口分别为 `18472`、`19472` 和 `17972`。通过 `/openapi.json` 查看接口。Nginx、FastAPI、Python worker、PostgreSQL、Redis 均有健康检查。宿主端口、`JWT_SECRET`、`DB_PASSWORD` 和 `SEED_DEMO` 在 `.env` 配置。

| 角色 | 演示密码 | 业务权限 |
|---|---|---|
| operator | `operator-hexin-demo` | 建训练段、登记波形、提交诊断、派发补练卡 |
| admin | `admin-hexin-demo` | 验证并签收待办补练 |
| viewer | `viewer-hexin-demo` | 查看组号、动作序列、划程判定和签收 |

## 练习段剧本

1. 09:00，查看 `GROUP-PINE`，回位基准为两刻。
2. 09:10，登记训练段 `SIM-PINE-043` 的 16 个模拟时间点。第 5 刻漏传，封段接口会列出缺点。
3. 09:11，补齐缺点后封段。worker 从 48 个标注波形拟合转移和发射表。
4. 09:12，动作路径包含短回位、正常划程和断开的抓桨。正常划程无法派发补练。
5. 09:14，给短回位窗口开“回位等待”补练卡，由另一位账号核对并签收。
6. 09:24，另一段样本数量完整但只包含拉力中段，无法形成起止上下文，留档为不可诊断。

## 新旧台架与采样密度

新台架每个动作采两遍（`sampling_density=2`），旧台架采一遍（`sampling_density=1`）。双密度段的 `sample_count` 与 tick 上限放宽到 160/159，原始波形占满无缺号的 `0..2N-1`：偶数 tick `2i` 是与旧台架第 `i` 拍对齐的主采样，奇数 tick `2i+1` 是动作内第二遍。

解码前 `domain/density.py` 把双密度波形降采样回旧台架网格（取偶数 tick 并把 `2i` 折算为 `i`），后续 HMM/Viterbi 看到的观测与旧台架逐拍一致；按圈窗口的回位阈值按密度换算、坐标乘回原始网格。因此同一物理动作在新旧台架上得到**相同的动作路径、相同的补练结论与补练卡**，不会出现“旧台架判短回位、新台架误判正常而漏开卡”。解码相位写回原始网格的偶数主采样 tick，保证 `decoded_ticks → sensor_ticks` 外键精确对齐。

密度允许在建段时留空。密度不明的段封段后**不进入解码队列**，直接置为 `unsupported / sampling_density_unknown`，绝不产生任何与旧台架不同的结论或补练卡。operator 通过 `POST /segments/{id}/density` 补登记密度后，复用原 segment id 重新入队，结论与卡不重复。worker 中断后段仍停在 `decoding` 时，用 `POST /segments/{id}/retry` 从原段重试；解码采用状态守卫与“先清后插”的幂等写入，配合 `drill_cards(segment_id,start_tick)` 唯一索引，同一段最终只有一份结论和一张补练卡。

封段与出结果分别记录 `sealed_at`、`diagnosed_at`。`GET /segments/{id}/sla` 回查单段封段→结果耗时（毫秒），`GET /groups/{code}/sla` 给出最近一批（默认 60 段）的最近秩 p95 与 3000ms 达标率，对应“一次连封 60 段、95% 的段不超过 3000 毫秒”的验收口径。

## 模型与接口

`POST /segments` 固定长度，`/segments/{id}/ticks` 追加唯一时刻，`/seal` 拒绝任何缺编号的训练段。两个模拟通道离散成 6 类，五态离散隐马尔可夫模型从标注序列计数、加平滑并估计初始分布、转移概率和发射概率。Viterbi 在对数域求完整最优路径，不用阈值直接指派动作。每次解码保存参考 SHA-256、最优路径对数似然和按圈结论。相关阈值只用于教室模拟和补练登记。

`GET /groups/{code}` 和 `GET /segments/{id}` 查看分组、动作路径、补练卡与签收。补练由 `/lesson` 绑定异常划程起点，`/acknowledge` 记独立账号。密度补登记走 `/segments/{id}/density`，中断重试走 `/segments/{id}/retry`，回查 SLA 走 `/segments/{id}/sla` 与 `/groups/{code}/sla`。状态与枚举在 010 至 050 的 SQL 迁移和 `backend/domain/`，角色使用 `core/access.py`。可安装 `backend/requirements.txt`，配置数据库和 Redis 后从 `backend/` 启动 `uvicorn main:app` 和 `python -m core.queue_worker`。许可证见 `LICENSE`。
