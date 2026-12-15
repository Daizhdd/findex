# 参与贡献 · Contributing to Findex

欢迎向 **拾序 · Findex** 提交 Issue、功能建议或 Pull Request！

## 设计底线（重要）

任何新功能或重构必须遵守以下核心原则：
1. **零侵入保证**：索引、分类、预览、体检功能严禁移动、重命名或修改用户的原始文件。
2. **安全边界**：所有本地文件读取、缩略图生成、预览与外部打开接口，必须严格校验目标路径归属于已挂载目录。
3. **测试护航**：涉及扫描器、数据库、规则分类或镜像导出的改动，请在 `backend/tests/` 中补充对应单元测试。

## 本地开发环境

### 后端（Python 3.11+）
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
pytest -v
uvicorn app.main:app --reload --host 127.0.0.1 --port 8765 --no-proxy-headers
```

### 前端（Node.js 20+）
```bash
cd frontend
npm ci
npm run dev
```

开发时请使用 Vite 的同源 `/api` 代理。后端测试请参照 [test_core.py](./backend/tests/test_core.py) 指定回环 `base_url` 和匹配的 `Origin`，并使用临时数据库。详见[本机启动与 API 访问](./docs/local-access.md)。

提交 PR 前请确认以下两项均无报错：
- `pytest -v`（后端测试全绿）
- `npm run build`（TypeScript 类型检查与生产构建通过）
