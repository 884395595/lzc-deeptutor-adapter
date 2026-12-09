# DeepTutor 1.7.5 构建、运行与设备安装验证

日期：2026-12-09。本次在工作站完成两个镜像及内嵌镜像 LPK 的实际构建。
CLI：`lzc-cli 2.0.9`；Docker：`29.10.1`；目标：`linux/amd64`。

## 当前懒猫镜像版产物

- 文件：`cloud.lazycat.app.deeptutor-v1.7.5-lazycat.lpk`，1247232 字节，约 1.19 MiB。
- SHA-256：`2da700a2ef52e5f6f77aab0ec940ac8e1149a587ad263c256c60b900aa70cf04`。
- 通过 `lzc-cli appstore copy-image` 将两个阿里云镜像转存至官方仓库。
- 转存后的镜像与源镜像文件系统层、平台和运行配置一致。
- 与已安装测试的阿里云 LPK 比较，只替换了两个镜像地址，包元数据、
  路由、挂载、权限、Compose 覆盖、图标及文件选择器脚本均一致。
- `lzc-cli lpk lint` 无警告。本轮仅生成 LPK，没有安装该变体。

镜像地址和转存来源记录见 [官方镜像版构建记录](releases/1.7.5-lazycat.json)。

## 阿里云镜像版设备验收

- 文件：`cloud.lazycat.app.deeptutor-v1.7.5-aliyun.lpk`，约 1.2 MiB。
- SHA-256：`9d02f6cdb01a2c785eb19162c577212e9fca2bc80e009071945d0caeef454b05`。
- 使用已经验证的同一组镜像，以阿里云地址及固定摘要引用。
- 通过 `lzc-cli lpk install ... --apk n` 完成商店版 1.5.8 的原地升级；
  升级前已备份完整应用持久化目录及旧 LPK。
- 设备上三个服务均 healthy，前端及 API 代理返回 HTTP 200。
- 设备上通过内部 runner 域名成功执行 NumPy/Pandas，命令内存限制为 512 MiB。
- 实际容器挂载已核对：原数据目录保留，runner 工作区和 CLI 工具只读，
  `outputs` 子目录可写。

微服清单不接受 `binds` 的 `:ro` 后缀，已将只读设置改为完整的 Compose
volume 覆盖，源路径通过设备提供的 `LAZYCAT_DEPLOY_ID` 环境变量解析。
当前产物记录见 [阿里云镜像版构建记录](releases/1.7.5-aliyun.json)。

## 历史内嵌构建产物（已替换）

以下保留首次工作站构建的追溯信息。旧内嵌 LPK 尚未包含上述微服挂载
语法修复，应使用当前阿里云版或通过最新脚本重新构建内嵌包。

- 文件：`cloud.lazycat.app.deeptutor-v1.7.5.lpk`。
- 字节数：`1380043776`，约 1.29 GiB。
- SHA-256：`2c03f5bbfc6aaf46e2011e2930c3ef45169e0e696648de3b179a20a1bb89f9e2`。
- 打包源码提交：`a3b45fe36336aee345362d8b11bf14c2bdcb9eab`。
- 官方源码基线：`2f3eada2f7e756d8ff1efa0045722357b6ecd3a6`。
- 两个镜像全部内嵌，包含 41 个去重后的镜像层，不依赖原维护者的镜像地址。

来源及镜像配置摘要另见 [构建记录](releases/1.7.5.json)。官方 `main` 快照
在 `v1.7.5` 标签之后还有 187 个提交，不能把本产物视为该标签的原样构建。

## 已通过

- 完整 Next.js 生产构建及 TypeScript 检查。
- 完整 Python 依赖安装；`pip check` 无依赖冲突。
- 适配脚本的可选镜像源、默认配置兼容性和非法 URL 拒绝检查。
- CLI 2.0.9 新机器基础镜像预拉取的构建入口检查。
- 主程序在只读根文件系统及清单中的 tmpfs、数据挂载下启动，
  `/health/ready` 返回 200。
- 前端 HTML 加载、`/api/auth/status` 代理和前端 `/ws` WebSocket 升级握手。
- 主程序通过清单中的内网 runner 域名调用真实沙箱，使用 UID 1000 执行。
- 在 512 MiB 命令地址空间限制下加载 NumPy、Pandas 和办公文档库，
  读取只读源文件并生成共享输出文件；显式数值库线程数设置仍优先。
- 沙箱拒绝修改只读源工作区、CLI 工具目录和容器 `/etc`，
  拒绝在允许目录之外执行命令。
- 主容器重启后恢复健康，测试源文件、生成文件和运行设置保留。
- 实际 LPK 中的包 ID、版本、权限、客户端限制、路由、两个服务、
  文件选择器注入和 Compose 覆盖与源码配置一致。
- 图标和注入脚本字节一致；45 个 OCI 内容块逐一通过 SHA-256 校验。
- 包内镜像的文件系统层与运行测试所用镜像一致；本地取回副本的 SHA-256
  与工作站原件一致。测试容器及专用网络已清理。

## 工作站构建条件

默认 Docker 桥接网络出现外网下载超时，同一下载在宿主网络正常。
本次只为构建进程使用 `--network=host`，并选择文档中的国内下载镜像源。
工作站复用入口为 `/data/lpk-builds/run-deeptutor-build.sh`，构建日志在
`/data/lpk-builds/logs/`，源码和原始产物在 `/data/lpk-builds/lzc-deeptutor/`。

## 尚需交互验收

已完成现有 1.5.8 数据目录的备份、原地升级及设备端基本运行检查。
原有聊天和知识库的完整业务功能、懒猫客户端文件选择器交互、实际模型调用
以及 ARM64 仍需单独验收。
