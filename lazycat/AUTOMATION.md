# DeepTutor 自动构建和官方商店更新

适配仓库：<https://github.com/884395595/lzc-deeptutor-adapter>。
上游：<https://github.com/HKUDS/DeepTutor>。
执行器及 Skill：<https://github.com/lazycat-adapter/lazycat-action/blob/main/skills/lazycat-github-action/SKILL.md>。

## 更新策略

监控正式稳定 Git 标签，排除预发布版本；要求同名正式 GitHub Release 提供更新日志。
候选版本必须严格高于 1.7.5。当前已测试包基于提交
`2f3eada2f7e756d8ff1efa0045722357b6ecd3a6`，比正式 v1.7.5 晚 187 个提交。
`lazycat/ci/baseline.json` 记录已测试基线，不宣称该快照已经发布商店。
新候选必须包含前一基线提交，避免新标签实际丢失当前内容。

真实运行从同一确切上游 SHA 构建两个 linux/amd64 镜像，推送 GHCR，测试通过后转存，
生成 LPK，并向原应用 `cloud.lazycat.app.deeptutor` 提交官方审核。不会安装到设备。
GitHub 保存 CI 配置和状态；Gitee 保留原迁移仓库，没有自动双向同步。

## 首次启用

1. 将配置推送到 GitHub 默认分支。原上游 16 个工作流已归档到
   `.github/upstream-workflows/*.disabled`，避免运行不相关的桌面端和 PyPI 发布。
2. 在仓库 Actions Secrets 配置 `LZC_API_TOKEN`，使用有原应用权限的懒猫开发者 PAT。
   GHCR 使用自动提供的 GITHUB_TOKEN，无需额外 GitHub PAT。
3. Actions → **Update DeepTutor for LazyCat** → Run workflow，保留 `dry-run`。
   当前应正常等待高于 1.7.5 的版本，不构建、不送审、不生成虚假状态锁。
4. Actions → **Initialize DeepTutor GHCR packages** → Run workflow。
   该一次性任务从阿里云公开仓库按固定摘要将已测试镜像复制到你的 GHCR，
   便于预先设置公开读取；不送审。GitHub Runner 不直接读取需要鉴权的懒猫仓库。
5. GitHub 个人主页 → Packages → 分别打开 `lzc-deeptutor` 和 `lzc-deeptutor-runner` →
   Package settings → Change visibility → Public。两个包都需要公开。
   如账号策略要求，确认 Manage Actions access 允许本适配仓库写入。
6. 仓库 Settings → Secrets and variables → Actions → **Variables**，
   添加 `LAZYCAT_AUTO_PUBLISH=true`。这是变量，不是 Secret。
   每天北京时间约 11:17 检查，GitHub 实际调度可能延迟。

未开启变量时，定时任务只检查。手动取消 dry-run 不依赖变量，会对符合门槛的候选真实构建送审。
上游最高标签仍为 1.7.5 时，即使开启真实运行也会正常等待。

## 构建与测试

`lazycat-action.yml` 使用 Version 2 和 `build.prepare.mode: images`。
当前执行器一次源码准备只接受一个输出镜像，所以前置步骤先构建两个定制镜像。
工作流基于官方模板及可复用工作流的状态提交、审核、Release 作业适配，
直接调用固定版本官方 Action `lazycat-adapter/lazycat-action@v1.11.0`，没有 fork 执行器。
专用工作流在同一工作目录保留候选计划、实际测试摘要和打包校验；
通用可复用入口目前没有接收这些前置测试证据的参数。

构建上下文为 `.lazycat-ci/source` 中精确检出的上游源码，不使用此仓库最初导入的源码快照。
`lazycat/ci/prepare.py` 保留 supervisor 日志、Bookworm 镜像及 runner 数值库线程适配。
上游 Dockerfile 结构不满足替换条件时停止，需维护适配。

镜像仓库分别为 `ghcr.io/884395595/lzc-deeptutor` 和
`ghcr.io/884395595/lzc-deeptutor-runner`，标签为 `<上游版本>-<提交前12位>`。
初始化镜像使用不同的 `baseline-1.7.5-2f3eada2f7e7` 标签，不冒充正式标签构建。
构建关闭 provenance 和 SBOM 附件，避免此前 OCI 空配置兼容问题。

升级测试用隔离容器和临时数据，覆盖当前 manifest 基线创建笔记本、学习记录，
升级及重建后读取，前端和就绪接口，512 MiB 限制下 NumPy/Pandas 执行，
以及 runner 输入只读、输出可写。它不覆盖真实模型密钥下的 LLM 生成或全部登录模式。

首次基线从阿里云固定摘要拉取；后续基线按真实状态锁将当前 manifest 镜像映射到
同版本 GHCR 源摘要，不直接从懒猫仓库拉取。无法匹配时停止测试。

两个镜像按推送返回的摘要测试；上游在计划后改变时，更新日志校验拒绝继续。
`lzc-build.ci.yml` 由普通 `lzc-build.yml` 派生，保留全部运行时覆盖配置；
打包前再次核对 manifest 中的两个源摘要与测试摘要一致。最终 image 使用官方实际返回地址。

## 状态、审核与下载

`.lazycat-action.lock.yml` 由真实执行器生成并提交，记录源身份、镜像、LPK 和审核历史。
不要复制别人的锁、手写成功状态或删除锁强制重发。工作流配置 contents: write 和 packages: write；
如默认分支受保护，按仓库政策允许状态写入，不直接关闭保护。

打包状态先提交。送审与 GitHub Release 是独立作业，Release 失败不阻断送审。
Release 仅附加版本化 LPK；内部校验 SHA256，不另外上传 checksum 文件。
需要核对实际审核 ID/状态；工作流成功不等于审核通过。

修复被拒绝源后，手动关闭 dry-run、打开 retry-rejected。
同一源仍待审核但需修改打包时，使用独立的 force-rebuild。两者不能同时使用。

## 本地检查

安装 PyYAML 6.0.3 后执行：

```bash
python3 -B lazycat/ci/pipeline.py validate
python3 -B lazycat/ci/test_pipeline.py
lazycat-action run --operation check --config lazycat-action.yml --dry-run
```

只读计划可能为旧标签推导下一个应用版本，是否允许构建以工作流稳定版本门槛为准。
check 不带 --dry-run 会真实转存和构建。CI 打包要求本次测试证据；
普通手工打包仍使用 `lzc-build.yml` 与 `scripts/lazycat/build.sh`。
凭据、生成的 LPK 和真实应用数据均不提交 Git。
