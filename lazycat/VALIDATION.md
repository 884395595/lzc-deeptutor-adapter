# 本次迁移验证

日期：2026-12-09。CLI：`lzc-cli 2.0.9`。

## 已通过

- 主镜像：`docker buildx build --call=check -f Dockerfile.lazycat .`，无警告。
- runner 镜像的最终适配：`docker buildx build --call=check -f Dockerfile.runner.lazycat .`，
  无警告；完整构建已通过解析进入依赖下载。
- 适配生成脚本：重复执行输出一致；默认最终阶段为 `production`；
  模拟上游 Python 基础版本变化时，脚本正确拒绝继续生成。
- 构建入口：`bash -n scripts/lazycat/build.sh`。
- 注册表模式 LPK 结构：用测试镜像引用执行实际 `lzc-cli project build`，
  然后解包验证应用 ID、版本、客户端限制、两个服务、路由、注入参数、
  Compose 覆盖以及图标和文件选择器的实际字节。该测试包引用占位镜像，
  仅用于检查打包过程，验证后已删除，不作为可安装的新版本交付。
- 沙箱挂载和协议：使用与生成 runner 相同的 Python Bookworm 基础镜像，
  只读挂载当前上游的 `server.py`，以 UID/GID 1000 运行，
  应用本次清单的工作区、输出目录和 CLI 工具目录挂载及容器权限限制。
  `/health` 成功；`/exec` 能读源文件并写入共享输出；拒绝写入工作区其他位置、
  CLI 只读目录和容器 `/etc`；拒绝在允许目录之外执行。测试容器已移除。
- 商店包与旧仓库注入脚本 SHA-256 相同；商店镜像 OCI 来源标签已记录。
- 上游 `deeptutor/`、`deeptutor_cli/`、`web/` 和两个原 Dockerfile 未做源码修改。

## 尚未完成

完整 runner 镜像构建在 Debian 8.8MB 包索引下载阶段长时间没有进展。
HTTP 和 HTTPS 两种方式均尝试过，随后停止该下载构建；没有遇到应用代码
编译错误，也不能据此声称完整镜像已构建成功。保留 HTTPS 和重试配置，
与上游主镜像当前的下载策略保持一致。

完整主镜像（前端构建和全部 Python 依赖）、嵌入镜像的最终新版 LPK、
ARM64、真实微服安装、1.5.8 用户数据升级、浏览器文件选择器实际交互及
模型调用没有完成运行验收。原始商店包及本地原始解包文件保持原样。

Gitee 目标地址在调查时返回 HTTP 404，空仓库尚未创建，尚未远程推送。
