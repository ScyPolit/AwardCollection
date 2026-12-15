# 第三方组件与素材

此文档说明主要来源，不替代每个依赖自己的许可证。Python 与 JavaScript 依赖版本由对应的约束文件及锁文件记录，再分发时应同时保留相关声明。

| 组件 / 素材 | 本仓库位置 | 许可与来源 |
| --- | --- | --- |
| AwardCollection 原创业务代码、项目品牌 SVG | 根目录、backend、业务适配等 | [MIT](LICENSE)；不覆盖第三方代码和上传素材 |
| Pure Admin 管理界面基础 | frontend | 上游 [pure-admin-thin](https://github.com/pure-admin/pure-admin-thin)，[MIT 声明](docs/upstream/frontend/ADMIN-LICENSE) |
| 管理界面图标 | frontend/src/components/ReIcon | [Element Plus Icons](https://github.com/element-plus/element-plus-icons)、[Remix Icon](https://github.com/Remix-Design/RemixIcon) |
| 离线存储类型 | frontend/src/utils/localforage | [localForage 类型声明](https://github.com/localForage/localForage/blob/master/typings/localforage.d.ts) |
| 模板库卡片页参考 | docs/upstream/pure-admin-card-list | [来源与改动说明](docs/upstream/pure-admin-card-list/SOURCE.md)，保留上游 MIT |
| PPTist 编辑器及本项目修改 | frontend/ppt-editor | [原始 AGPL-3.0 文本](docs/upstream/frontend/EDITOR-LICENSE)，[版权、版本与修改记录](docs/upstream/frontend/MODIFICATIONS.md) |
| 公式绘制 | frontend/ppt-editor/src/utils/hfmath | 基于 [hfmath](https://github.com/LingDong-/hfmath) 扩展 |
| HTML 解析与 SVG 编码 | frontend/ppt-editor/src/utils/htmlParser、svg2Base64.ts | 分别参考 [himalaya](https://github.com/andrejewski/himalaya) 和 [svg64](https://github.com/scriptex/svg64) |
| 内置字体 | backend/font-assets | [固定来源、摘要与授权](backend/font-assets/README.md) |
| 学校标识、部门公章、用户字体、模板内容 | 实例静态资源及上传文件 | 独立素材；部署方需取得相应授权，代码许可不授予这些素材的权利 |

本地版不在编辑器菜单中提供上游项目、许可或源代码链接。上表归档了原始许可与来源。独立授权的适用产品、版本、部署和分发范围以相应协议为准。部署到其他环境或对外交付前，请核对该环境适用的署名及源代码提供条件。

项目 README 中的 AwardCollection Logo 与封面是原创项目标识；其中的示意证书不作为真实签发凭证，也不代表学校认可或授权。
