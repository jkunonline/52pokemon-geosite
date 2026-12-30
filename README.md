# 52Pokemon GeoSite

[查看全部分类和域名](stream.text.list) · [修改域名](overrides.txt) · [查看构建](https://github.com/jkunonline/52pokemon-geosite/actions/workflows/build.yml) · [下载最新版](https://github.com/jkunonline/52pokemon-geosite/releases/latest)

[Xray 格式列表](stream.xray.list) 按分类给出带 domain: 前缀的规则片段，包含注释和尾逗号，不能直接作为完整 JSON 导入。两份列表均为自动生成的分类清单。

## 如何修改域名

1. 在 [域名表](stream.text.list) 搜索分类名或域名。
2. 打开 [overrides.txt](overrides.txt)，点击铅笔。每行写一条，开头的 `+` 表示添加，`-` 表示从该分类移除。下方仅为格式示例。
   
   ```text
   + stream-abema video.example.com
   - stream-abema old.example.com
   ```

3. 将示例域名换成实际域名，提交到 main。查看 Actions 是否成功，随后在域名表核对结果。若要恢复跟随上游，删除对应的自定义行。
4. 已安装自动更新的节点会在下次定时检查时获取新版库。数据库变化时，更新程序会重启 SHABI。

每日同步 [1Stream](https://github.com/1-stream/1stream-public-utils/blob/main/stream.text.list) 后再应用自定义修改。直接编辑 stream.text.list 的内容会被下次构建覆盖。请勿在公开仓库写入账号、密码或节点配置。

只填写已有分类及纯域名，不写协议、路径或通配符。不要重复填写同一对分类和域名，也不能清空分类。移除一条记录后，父域名、其他分类或节点上的旧规则仍可能匹配。出口地区由服务器 poke.json 的路由顺序和 outbound 决定。

## 一键接入数据库

在 Debian 上用 root 执行。需已安装 SHABI、curl 和 Python 3，已准备 /opt/shabi/poke.json 和 poke.yml，使用 sbc@poke 和默认 geosite.db 路径。

```bash
curl -fsSL --retry 3 https://raw.githubusercontent.com/jkunonline/52pokemon-geosite/main/install.sh -o /root/52pokemon-install.sh && bash /root/52pokemon-install.sh
```

仅安装数据库与定时更新，不改分流配置。运行中的节点换库会短暂重启，库相同则跳过。未启动的服务需自行启动。每天北京时间 05:15–05:30 检查。用 `52pokemon-geosite disable` 停止定时更新。
