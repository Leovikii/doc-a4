# doc-a4

批量将两页 A3 的 DOCX 转为横向 A4 双面打印 PDF。适用于第一页为横向 A3、右侧带存根和竖向裁切虚线，第二页为纵向 A3 的模板。第一页整体等比缩放，第二页内容靠右，左侧留空，并在镜像后的裁切线右侧额外留出 5 mm。PDF 保留文字和矢量内容。

## 运行

0.1.0 的离线安装包面向 Linux ARM64，下载约 240 MiB，安装约占 720 MiB。它在 `/opt/doc-a4` 提供与 WSL 验证环境一致的 Writer 25.2.3、Python 3.13.5、PyMuPDF 1.25.4、Noto CJK、DejaVu 及相应运行库。安装后不需要联网或从麒麟软件源下载转换组件。

```sh
sha256sum -c doc-a4_0.1.0_arm64.deb.sha256
sudo dpkg -i ./doc-a4_0.1.0_arm64.deb
doc-a4 --check
doc-a4
```

直接运行会提示输入 DOCX 文件或目录以及输出目录。也可直接传参。

```sh
doc-a4 "/路径/原件.docx"
doc-a4 "/路径/原件目录" "/路径/输出目录"
```

默认输出到原件目录内的 `A4_PDF`。批量转换只处理所选目录下的 DOCX，跳过 Word 临时文件。转换成功会替换同名 PDF，单个文件失败会继续处理剩余文件，整批返回非零状态。原件 DOCX 保持原样。

打印设置为**横向 A4、实际大小（100%）、双面短边翻转**。

也可通过 `dpkg-deb -x doc-a4_0.1.0_arm64.deb ./doc-a4-test` 解包到独立目录，在该目录之外运行 `./doc-a4-test/usr/bin/doc-a4 --check`。这适合无管理员权限时验证运行环境。

## 构建

在 Debian 13 WSL 运行。构建需要 APT、Debian 软件源密钥环、Python 3.11 或更新版本、`dpkg-deb` 和 `patchelf`。从 Debian 签名索引下载 ARM64 依赖，并从历史快照选择与原件回归一致的 Writer 维护版。

```sh
work=$(mktemp -d)
sh packaging/fetch-runtime.sh arm64 "$work"
python3 packaging/build.py arm64 "$work/archives" dist
(cd dist && sha256sum doc-a4_0.1.0_arm64.deb > doc-a4_0.1.0_arm64.deb.sha256)
```

将以上两个命令的 `arm64` 换成 `amd64` 可构建 WSL 回归用的包。包内的 `runtime-packages.tsv` 记录每个组件的版本、架构和 SHA-256，第三方版权信息随各组件保留。转换时使用包内的动态加载器和库。

## 回归测试

在装有 PyMuPDF 的环境中运行。单元测试现场生成裁切线样例。PDF 检查脚本验证横向 A4、裁切线和背面留白，传入 `--baseline` 可逐页对比同名 PDF 的渲染结果。

```sh
python3 -m unittest discover -s tests
python3 tests/verify_pdfs.py "/路径/待检查 PDF 目录" --baseline "/路径/参考 PDF 目录"
```

## 许可证

项目使用 GPL-3.0。归档中的第三方包来自 [Debian](https://deb.debian.org/debian/) 和 [Debian 安全仓库快照](https://snapshot.debian.org/archive/debian-security/20261127T000000Z/)。
