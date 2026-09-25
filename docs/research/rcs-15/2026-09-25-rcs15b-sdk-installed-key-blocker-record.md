# RCS-15B — SDK Installed / API-Key Blocker Record

- Date (UTC): 2026-09-25
- HEAD: `e458222b…`(master, ahead 3;worktree 271→272? 实际: 环境包安装不在 git 内;repo 文件零新增)

## Environment Resolution(§4,授权范围内)

```text
SDK     = typesafe-sdk 0.7.1 INSTALLED(pip;官方 SDK)
依赖变化 = 新增 httpx2 2.13.1 / httpcore2 2.13.1 / truststore 0.10.4
副作用  = 无 Frozen Zone / 无 sigforge 源码修改
KEY     = TYPESAFE_API_KEY = ABSENT
→ 按 §4:STOP(API 调用未执行;不生成/不猜/不搜索 key)
```

## NOT RUN(被 key blocker 阻断)

```text
Q-CHOICE / Q-SCORE / Q-NOUL API validation(各含 Run A/B/C determinism)
resolved model 验证(jev-latest → jev-1.13.0)
immutable evidence 实测
qualification compatibility 实测
```

## Ready-to-Run 状态

```text
validation fixture 已冻结(docs/research/rcs-15/validation-fixture.json):
  state_fingerprint        = bbcb13d1ea874ecf2ddac7a31c35aebe7b66f26e463f5fff68beeae03d7293c2
  question_schema_fingerprint = 6aad741776731fadcee58f0a7f928666a2212aaf608e802799b8322ecb5d05e1
endpoint = POST https://api.typesafe.ai/v1/systemone(官方)
SDK      = typesafe-sdk 0.7.1(官方,已装)
→ Human 设置 TYPESAFE_API_KEY 后,RCS-15B 可立即重跑(零额外准备)
```

## Next Legal Action

```text
Human:在环境中设置 TYPESAFE_API_KEY(console.typesafe.ai 创建),
  然后下达重跑 RCS-15B 的指令。
agent:未获得 key 前不调用 API、不重试、不寻找凭据。
```
