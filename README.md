# Loon

老沫自用的 Loon 分流规则：1,061 份多源综合版（.list，无策略版，引用时用 `policy=` 指定策略组）。作者：Tanin4527。

> 所有规则只含域名与 IP 段，不含任何节点、订阅或账号信息。仓库公开，raw 地址可直接订阅。

综合版清单（来源、条目数、短链）：见 [`INDEX.md`](INDEX.md)。

姊妹仓：[Clash](https://github.com/Tanin4527/Clash)（mihomo 版，与本仓同源同内容、仅格式不同）、[Full](https://github.com/Tanin4527/Full)（上游全量存档，综合版的合并取源）。

# 感谢

本仓库的规则数据全部来自互联网上开源作者与项目的无私分享，笔者只做了搬运、归类与格式转换。感谢以下作者与团队的辛勤付出，没有他们的长期维护，就没有这份合集。

以下排名不分先后：

| 作者 | 项目 | 对本仓库的贡献 |
| --- | --- | --- |
| [@blackmatrix7](https://github.com/blackmatrix7) | [ios_rule_script](https://github.com/blackmatrix7/ios_rule_script) | Meta 全量同步、Mirror 规则集与 Full 镜像的主要数据源（GPL-2.0） |
| [MetaCubeX 团队](https://github.com/MetaCubeX) | [meta-rules-dat](https://github.com/MetaCubeX/meta-rules-dat) | geosite / geoip 全量镜像，LAN、ESET 规则集与国家 MMDB 的来源 |
| [v2fly 社区](https://github.com/v2fly) | [domain-list-community](https://github.com/v2fly/domain-list-community) | geosite 的原始社区数据源（MIT） |
| [aapls](https://rules.aapls.com) | [rules.aapls.com](https://rules.aapls.com) | Ai 清单，Meta 清单中 Muse / Meta AI 条目与 Ai 整表的来源 |
| [@viewer12](https://github.com/viewer12) | [OverseasAI.list](https://github.com/viewer12/OverseasAI.list) | Manus 条目与整表的来源 |
| [@P3TERX](https://github.com/P3TERX) | [GeoLite.mmdb](https://github.com/P3TERX/GeoLite.mmdb) | ASN 数据库，配置中已改直引其原始发布 |
| [@iKeLee（luestr）](https://github.com/luestr) | Clash_Sample | 本仓早期使用的配置模板与分流集，其数据同源于 blackmatrix7；自 2026-12-02 起配置已不再直引 kelee.one，改走上游原源与自有镜像，模板出处仍在此致谢 |
| [RIPE NCC](https://stat.ripe.net) | RIPEstat | Meta 两个 ASN 的公布网段数据服务 |
| [Sectigo](https://crt.sh) | crt.sh | LinuxDO 子站的证书透明日志数据服务 |

各上游数据按其各自许可证使用；blackmatrix7 的 GPL-2.0 条款随其文件一同保留（各分类文件夹内附上游说明文件）。

如有遗漏，绝非有意，欢迎指正补上。各位原作者如认为本仓库的镜像方式不妥，也请不吝告知（可提 Issue），笔者将第一时间处理。

## 使用声明

**本仓库仅供仓库作者个人学习与自用，不作任何商业用途，不出售、不付费分发。** 规则数据版权归各上游原作者所有；如上游作者认为镜像不妥，请提 Issue，将立即处理。
