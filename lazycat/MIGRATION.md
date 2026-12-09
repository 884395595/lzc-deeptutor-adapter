# 懒猫打包迁移记录

核对日期：2026-12-09。目标托管地址：`gitee.com/rich_mona/lzc-deeptutor`。
本次目标是保存可追溯的适配层，并以最新上游源码准备独立维护的打包仓库。

## 三个基线

| 来源 | 固定标识 |
| --- | --- |
| 旧打包仓库 `whoamihappyhacking/lzc-deeptutor` | `5d895849aeac41a0f671207be843f46111361b00` |
| 旧仓库对应的官方公共祖先 | `59f499b2c3c80edede0d4e853382dad745b96c67` |
| 本次采用的官方 `main` 快照 | `2f3eada2f7e756d8ff1efa0045722357b6ecd3a6` |
| 调查时最新正式标签 `v1.7.5` | `a3bbcc70b34bd19d603fd1c702cc40c5936105a7` |
| 本地商店包 | `cloud.lazycat.app.deeptutor-v1.5.8.lpk` |
| 商店包 SHA-256 | `8722d3b567e30f5a10237c22037ff86edc13baf58b5781f16da507c55a777c93` |

最新 `main` 的源码版本字段是 `1.7.5`，已在该标签之后增加 187 个提交。
当前包版本设为 `1.7.5`，源码精确来源以上述 SHA 为准。

## 旧仓库专有改动

公共祖先之后，旧仓库只有两个专有提交：

- `5f60a628d0b77b1b0cddc2d0feab818da063a9b8`：新增打包配置、注入脚本和 Docker 调整。
- `5d895849aeac41a0f671207be843f46111361b00`：README 添加懒猫构建说明。

二者共修改 8 个文件，没有修改 Python/TypeScript 业务源码。

| 适配 | 本次处理 |
| --- | --- |
| `package.yml` 元数据和权限 | 以实际商店包为基线，保留 ID、权限和客户端限制，版本更新为 1.7.5 |
| `lzc-manifest.yml` 路由及浏览器注入 | 保留 3782 入口、内网 runner URL、文件选择器参数及健康检查 |
| 主服务及 runner 内嵌镜像 | 保留 `embed:` 别名、本地 builder，从当前同一套上游源码构建两个服务 |
| 运行时 tmpfs | 保留临时可写目录；按当前上游 HOME 调整为 `/home/deeptutor` 并固定 UID/GID 1000 |
| Python 镜像固定 Bookworm | 保留在生成的 Dockerfile 中，两个 Python stage 和 runner 一起处理 |
| Rust minimal 安装 | 保留在生成的主 Dockerfile |
| runner 系统依赖下载 | 与当前主 Dockerfile 一致，使用 HTTPS Debian 源和重试，避免 HTTP 下载卡住 |
| Supervisor 文件日志 | 保留兼容处理，并增加大小限制和轮转 |
| Dockerfile 最终阶段切回 production | 保留，避免 CLI 默认打包 development 阶段 |
| 旧 Node 版本固定 | 采用当前上游的精确 Node 22 版本，不回退旧版本 |
| README 懒猫说明 | 整理为根目录 `LAZYCAT.md`，保存旧 README 补丁用于追溯 |

Docker 的旧差异保存在 `baseline/legacy-docker.patch`，旧说明保存在
`baseline/legacy-readme.patch`。原作者信息保留在补丁和旧仓库 Git 历史中。

## 商店包与旧仓库的额外差异

旧仓库 `package.yml` 仍为 `1.4.10`，实际商店包已是 `1.5.8`。
商店包新增 `unsupported_platforms: [ios, android]`，图标也不同。
本次使用商店图标，其 SHA-256 为
`829de746350d08930381a784aac7b526532cd37c670e7605e963d95e33bbb5c8`。

商店包文件选择器与旧仓库完全相同，SHA-256 均为
`f0cc087e00505308cdf826e9adbef8edf043da2d6430f4be5a6edc5ea98c9637`。
商店 Compose 覆盖与旧仓库 `compose_override` 内容一致。
商店清单使用两个已转存镜像，旧仓库使用内嵌镜像；其余服务结构基本一致。

读取商店包引用镜像的 OCI 配置，发现：

- 主镜像标签声明来源是官方 `ghcr.io/hkuds/deeptutor:latest`，版本为 `1.5.8`，
  源码 revision 为 `5a197bd143b8c644b1a33783f39bed40a5329a56`，构建于 2026-08-02。
- runner 声明来源是原维护者的阿里云镜像仓库，构建于 2026-06-24，
  没有源码 revision 标签。不能仅靠包元数据确定该镜像的完整源码。
- 两个商店镜像的架构均为 `linux/amd64`。

因此，商店版不是直接从旧仓库 HEAD 一次性构建出的同版本镜像组合。
来源标签详情保存在 `baseline/store-1.5.8/image-provenance.json`；这些是镜像
自身声明的元数据，不是完整源码审计。LPK 自身未包含这两个镜像的文件系统层。

## 为当前上游做的调整

主服务仍保留 `/lzcapp/var/data:/app/data`，增加原工作区到 `/workspace` 的别名。
runner 与上游当前 Compose 对齐：工作区只读，`outputs` 单独可写，CLI 工具目录只读，
允许的执行目录收窄到 `/workspace/outputs`。不再把整个用户数据目录交给 runner。
Compose 覆盖同步当前上游的只读根文件系统、capability 限制、进程和内存限制。

新上游已把 Supervisor PID 移到 `/tmp` 并调整了进程用户；原先关于
`/var/run/supervisord.pid` 的故障说明已不适用于这版。临时目录配置仍保留兼容性。

上游业务源码、Dockerfile 及其 Git 历史原样保留，适配通过独立脚本生成。
Gitee 负责源码托管，本地 builder 负责打包。公网镜像模式通过显式参数传入自己
发布的镜像，不依赖旧维护者的镜像仓库，也不依赖 GitHub Actions。

## 验证边界

后续在工作站实际构建时，补充了可选下载镜像源、CLI 2.0.9 所需的基础镜像
预拉取和本地镜像缓存排除。实测发现数值库默认线程分配会超过 runner 的
512 MiB 地址空间上限，因此增加 runner Python 启动默认线程数配置；
在相同限制下 NumPy、Pandas 和办公文档库的加载已验证通过，显式线程设置仍保留。

验证结果单独记录在 `VALIDATION.md`。实际设备安装、原数据升级、模型调用及
商店发布不属于已完成的静态检查，不能据此宣称运行验收通过。
