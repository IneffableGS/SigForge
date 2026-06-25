# ARM / Windows on ARM 运行说明

## sentence-transformers 与内存

在 **Windows ARM** 上通过 x64 模拟运行 Python 时，`sentence-transformers`（`memory` extra）可能：

- 首次加载极慢（数分钟）
- 进程崩溃（exit code `3221225477`）

**建议：**

1. 分析-only 场景：不安装 `memory` extra，或设置 `memory.enabled: false`
2. 使用原生 ARM64 Python 3.11+（若可用）
3. CI / 本地测试：跳过含 embedding 的用例，或限制 `pytest -k "not memory"`

## 推荐安装

```bash
pip install -e ".[dev,api,news,prediction]"
```

需要向量记忆时再单独安装 `memory` extra，并预留 ≥8GB 可用内存。
