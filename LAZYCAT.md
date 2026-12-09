# DeepTutor 懒猫微服打包维护

自动构建仓库：<https://github.com/884395595/lzc-deeptutor-adapter>。
原迁移仓库：<https://gitee.com/rich_mona/lzc-deeptutor>。
上游：<https://github.com/HKUDS/DeepTutor>。
本次迁移的来源和逐项差异见 [迁移记录](lazycat/MIGRATION.md)。
后续使用 `lazycat-action` 的流程和凭据要求见 [自动更新接入说明](lazycat/AUTOMATION.md)。

## 仓库结构

保留最初迁移的上游 Git 历史，本自动化仓库默认分支为 `main`，`origin` 指向 GitHub。
原 Gitee 工作副本的分支和 remote 不受影响。需要追溯上游与旧适配时，可以添加：

```bash
git remote add upstream https://github.com/HKUDS/DeepTutor.git
git remote add legacy https://github.com/whoamihappyhacking/lzc-deeptutor.git
```

| 文件 | 用途 |
| --- | --- |
| `package.yml` | 包 ID、版本、权限及商店元数据 |
| `lzc-manifest.yml` | 路由、服务、健康检查、持久化及文件选择器注入 |
| `lzc-build.yml` | 默认使用已发布镜像打小包，保留运行时 tmpfs 及沙箱限制 |
| `scripts/lazycat/prepare.py` | 从上游 Dockerfile 生成懒猫构建文件，遇到不匹配的上游改动时停止 |
| `scripts/lazycat/build.sh` | 默认镜像打包、`--source` 内嵌源码构建或传入镜像地址覆盖 |
| `lzc-content/` | 随 LPK 分发的文件选择器脚本 |
| `lazycat/baseline/` | 原仓库补丁、商店包配置及镜像来源证据 |

`Dockerfile` 和 `Dockerfile.runner` 保持上游原样；生成的 `Dockerfile.lazycat`、
`Dockerfile.runner.lazycat` 和 `dist/` 不提交到 Git。

## 历史：首次迁移到 Gitee

登录 `rich_mona`，创建空仓库 `lzc-deeptutor`，不要初始化 README 或许可证。
创建地址：<https://gitee.com/projects/new>。然后在本仓库执行：

```bash
git remote -v
git push -u origin HEAD:main
```

已有完整的上游历史和许可证，不需要重新初始化 Git，也不需要推送上游所有标签。
Gitee 的代码托管与镜像托管是两件事；源码内嵌打包不要求维护公网镜像仓库。
本节记录此前的本地构建迁移。当前 GitHub 自动化入口见
[自动更新说明](lazycat/AUTOMATION.md)；旧上游工作流已归档停用。

## 使用当前已发布镜像打包和安装

根目录 `lzc-manifest.yml` 已使用懒猫官方镜像仓库返回的两个 1.7.5 镜像地址。
默认打包不再构建或嵌入镜像，生成约 1.2 MiB 的 LPK：

```bash
bash scripts/lazycat/build.sh
lzc-cli lpk install dist/deeptutor.lpk --apk n
```

镜像需要能被目标微服拉取。当前清单已使用官方镜像；如覆盖为其他公网
镜像，上架前仍需先转存至官方镜像仓库。

## 从源码构建内嵌镜像 LPK

需要 Linux、Python 3、Docker Buildx 及 `lzc-cli 2.0.9`，构建时需要访问
Docker Hub、npm、PyPI 和 Rust 下载站点。首次构建会安装完整上游依赖。

```bash
npm install -g @lazycatcloud/lzc-cli@2.0.9
bash scripts/lazycat/build.sh --source
```

输出 `dist/deeptutor-source.lpk`。脚本先生成 `dist/lzc-build.source.yml` 和
`dist/lzc-manifest.source.yml`，从同一份默认配置保留路由、挂载及覆盖，
再使用本地 builder 构建并内嵌两个镜像。
构建入口会在需要时预拉取 Python 基础镜像，供 CLI 2.0.9 打包后的镜像检查使用。
CLI 2.0.9 的纯本地构建默认目标为 `linux/amd64`，不会自动探测设备架构。
ARM64 设备应通过下面的镜像构建方式指定 `--platform linux/arm64`。

如果构建机访问默认下载站点较慢，可只为本次构建设置镜像源：

```bash
export LAZYCAT_DEBIAN_MIRROR=https://mirrors.ustc.edu.cn
export LAZYCAT_NPM_REGISTRY=https://registry.npmmirror.com
export LAZYCAT_PYPI_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
export LAZYCAT_RUSTUP_DIST_SERVER=https://rsproxy.cn
export LAZYCAT_RUSTUP_UPDATE_ROOT=https://rsproxy.cn/rustup
bash scripts/lazycat/build.sh --source
```

这些设置只影响生成的构建文件；未设置时使用默认下载站点。
Debian 参数使用镜像站根地址，脚本会保留 `/debian` 和 `/debian-security` 路径。

构建完成后，可在测试设备安装：

```bash
lzc-cli lpk install dist/deeptutor-source.lpk --apk n
```

## 使用自己发布的镜像打包

如果需要重复分发小体积的 LPK，可先构建并推送到自己的公网镜像仓库。
`REGISTRY_PREFIX` 和 `IMAGE_TAG` 由维护者提供，不依赖原维护者账号。

```bash
python3 scripts/lazycat/prepare.py
export REGISTRY_PREFIX=your-public-registry/your-namespace
export IMAGE_TAG=1.7.5-lzc1
docker buildx build --platform linux/amd64 -f Dockerfile.lazycat \
  --provenance=false --sbom=false -t "$REGISTRY_PREFIX/deeptutor:$IMAGE_TAG" --push .
docker buildx build --platform linux/amd64 -f Dockerfile.runner.lazycat \
  --provenance=false --sbom=false -t "$REGISTRY_PREFIX/deeptutor-runner:$IMAGE_TAG" --push .
bash scripts/lazycat/build.sh \
  "$REGISTRY_PREFIX/deeptutor:$IMAGE_TAG" \
  "$REGISTRY_PREFIX/deeptutor-runner:$IMAGE_TAG"
```

建议实际分发时传入 `registry/name@sha256:...` 固定镜像内容。构建脚本会生成
`dist/lzc-manifest.registry.yml` 和 `dist/lzc-build.registry.yml`，保留与内嵌方案
相同的注入、存储及 Compose 覆盖。镜像必须能被微服拉取。

部分阿里云 ACR 仓库拒绝 BuildKit 默认生成的构建证明，报错
`unknown manifest class for application/vnd.oci.empty.v1+json`。上面的构建命令
关闭了 provenance/SBOM，以兼容这种仓库。对于已经构建并标记好的镜像，
可以用 `docker push --platform linux/amd64 <完整镜像地址>` 只推送运行平台的
镜像清单，不必重新构建；镜像索引中的附加证明不会随这次推送上传。

如果以后提交到应用商店，需要先对两个公网镜像分别执行
`lzc-cli appstore copy-image <镜像地址>`，再把返回的两个
`registry.lazycat.cloud/...` 地址传给 `build.sh` 重新打包。

## 后续同步上游

```bash
git fetch upstream --tags
git merge --no-edit upstream/main
# 若只跟随正式版，可将上面的 upstream/main 换成审核过的版本标签。
python3 scripts/lazycat/prepare.py
```

然后更新 `package.yml` 的版本，并检查 `lzc-manifest.yml` 的端口、健康检查、
工作区挂载是否仍与上游 `docker-compose.yml` 一致。适配脚本若报
`Upstream Dockerfile changed`，应审阅生成规则；不要直接跳过检查。
同一上游版本的再次打包也应使用新的包版本，避免相同版本对应不同内容。

重新构建、验证后提交并 `git push origin HEAD:main`。包版本与上游提交的关系记录在迁移记录中；
这次使用的是最新 `main` 快照，不能把它视为与 `v1.7.5` 标签完全相同。

## 运行与升级验证

应用 ID 保持 `cloud.lazycat.app.deeptutor`，域名及持久化根目录保持不变。
`/lzcapp/var/data` 挂载到主容器 `/app/data`；原工作区另以 `/workspace`
挂载。沙箱读取 `/workspace`，只可写其 `outputs/`，并只读访问安装后的 CLI
工具目录，不再挂载整个 `data/users`。新聊天工作区由上游放在
`/workspace/outputs/.deeptutor/chat/` 下，与两个容器的路径保持一致。
微服清单的 `binds` 只写源和目标路径；只读权限在 `lzc-build.yml` 的
`compose_override.volumes` 中声明，并使用运行时 `LAZYCAT_DEPLOY_ID` 解析
对应的应用数据目录。不要在 `binds` 中追加 Docker 的 `:ro` 后缀。

沙箱 Python 启动时通过 `lazycat/runner-sitecustomize.py` 将 BLAS、OpenMP 等
数值库默认线程数设为 1，避免在每条命令默认 512 MiB 的地址空间限制下
因线程内存分配失败而无法加载 NumPy/Pandas。调用者显式传入的线程数仍优先。

文件选择器使用浏览器注入和 `/_lzc/files/home`，没有增加容器文稿访问权限。
沿用商店包的 `ios`、`android` 不支持标记；移动端需单独验收后再放开。
当前采用上游默认的单 worker、内存协调及 SQLite，无须新增 Redis 或 PocketBase。
若已有设置启用了多 worker 或 Redis，则需要配套配置相应服务。

在真实设备升级前，备份应用的完整持久化数据。LPK 包本身不包含用户数据。
验收应覆盖：首次启动、原设置和知识库加载、流式聊天/WebSocket、上传与下载、
沙箱生成文件、已安装 CLI 工具、重启后数据保存。跨版本的数据兼容性以这次
实际升级验证为准。Supervisor 日志位于 `/tmp/deeptutor-*.log`，设置了轮转。
