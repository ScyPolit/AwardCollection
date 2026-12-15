# 校赛电子证书管理界面

管理界面负责账号、竞赛、模板版本、会签和证书档案。模板编辑器在同源子页面中运行，保存和预览由管理界面发起。

## 本地构建

在本目录运行以下命令。管理界面使用 pnpm，编辑器使用 npm，两份锁文件分别维护。

```sh
pnpm install --frozen-lockfile
npm --prefix ppt-editor ci --ignore-scripts
pnpm typecheck
npm --prefix ppt-editor run type-check
pnpm build
```

生产构建会把编辑器和渲染页复制到 `dist/ppt-editor/`。在 Windows 上可使用项目根目录的 Docker Compose 构建 Web 服务。

本地开发时分别运行 `pnpm dev` 和 `npm --prefix ppt-editor run dev`。管理界面代理 `/ppt-editor/` 到 18850 端口，代理 `/api/` 到 8000 端口。详见[编辑器说明](ppt-editor/README.md)。
