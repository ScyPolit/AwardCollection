# 部署初始模板与字体

本目录的 `private/` 保存部署方自己的初始资源包，不进入 Git 或公开 Release。
Docker 构建会将本目录复制进镜像；缺少私有资源包时，普通源码部署仍可正常启动。

生成当前学校的初始资源：

```powershell
python deploy/package_initial_assets.py --source testTemp/production-release-20261108/private/AwardCollection-production-seed.zip
```

生成物只包含模板画布、所需部门信息和上传字体，不包含账号、密码哈希、公章图片、签名私钥或业务数据。
当前资源为红底荣誉证书“标准模板”、宋体、华文行楷；另外 7 款字体沿用系统的内置字体初始化。

Compose 默认开启 `INITIAL_ASSETS_ENABLED`。启动时若已有有效超管，自动添加初始资源；
全新部署创建第一个有效超管后自动添加。以后的重启不重复添加，也不覆盖管理员的编辑、停用和删除。
模板公章位按部门代码映射到新环境的真实 ID，不导入任何实际公章。

已有本地演示环境可显式把原部门代码映射到演示部门：

```powershell
docker compose exec api python manage.py seed_initial_assets --department-map 001=TEST-A
```

资源包应随私有部署材料交付；从公开 Git 归档构建时，先把私有 `private/` 目录放回本目录再构建镜像。
私有部署 ZIP 的结构为 `private/manifest.json`、`private/templates/` 和 `private/fonts/`，解压到本目录即可。
可通过部署环境变量 `INITIAL_ASSETS_ENABLED=false` 关闭自动添加；这不会删除已经安装的模板和字体。
字体和图片的使用范围沿用部署方已有授权。
