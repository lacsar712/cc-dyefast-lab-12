# cc-dyefast-lab · 色牢度染厂台

其他垂类 · 纺织印染色牢度与出厂色卡。

- 后端：Falcon + Waitress + SQLite  
- 前端：多 HTML 真翻页 + 织机双栏靛蓝  
- 端口：**13400**  
- 账号：`dispatcher` / `dyefast`（写）或 `observer` / `dyefast`（只读）

## 主链八页（避开坞检/冷链/矿样/窑火同骨）

坯布入厂 → 染液配方 → 轧染开车 → 皂洗牢度 → 摩擦牢度 → 日晒牢度 → 色差判级 → 出厂色卡

## 本地

```powershell
cd claude-workspace\scripts
python _smoke_lab_access.py --dir ..\cc-dyefast-lab --keep-up
# http://127.0.0.1:13400/login
```

## F12 待判禁封样（LOT-玄青21）

- 色差判级停在「待判」时，出厂色卡封样写口按联读闸拒封，拒因取自联读条。
- 判级须经判级落锤口（`/api/grades/{id}/adjudge`）择定色差档；已判凭证入 `grade_ledger`，禁止回刷。
- 封样凭证入 `seal_ledger`（一批一封、一卡一封），封样簿正式集只读「已封样」。
- 联读齐套灯 `seal_lamp` 与阻断同源，待判亮红灯；色卡页灯红时封样按钮不可点。
- 双会话并发抢封验证：

```bash
python -I scripts/race_df_pendgrade_12.py
# 场景甲·已判抢封：一成一拒；场景乙·待判双拦：双拒且色差保持待判
```

