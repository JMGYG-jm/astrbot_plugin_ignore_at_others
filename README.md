# astrbot_plugin_ignore_at_others

独立版 **@他人消息过滤** 插件。

它从 `astrbot_plugin_group_chat_plus` 的同名能力拆出，用来避免机器人在群聊里插入别人之间的对话。典型场景是：用户引用/回复某条消息，并 `@` 另一个群友时，机器人不应该抢着回复。

## 功能

- 只处理群聊，不处理私聊。
- 支持群白名单：`enabled_groups` 留空为所有群启用。
- 支持过滤 `@其他人`。
- 支持过滤 `@全体成员`。
- 支持从消息组件和 aiocqhttp 原始消息段中检测 `at`。
- 命中过滤后只会禁止 AstrBot 默认 LLM 对话，不会阻止命令或其他插件继续处理消息。

## 关键配置

```json
{
  "enable_ignore_at_others": true,
  "ignore_at_others_mode": "allow_with_bot",
  "enable_ignore_at_all": true,
  "block_downstream_handlers": true
}
```

`ignore_at_others_mode`：

- `strict`：只要消息里 @ 了非机器人用户，就过滤。
- `allow_with_bot`：只 @ 别人时过滤；同时 @ 机器人时放行。

## 注意

插件依赖平台把 `@` 作为消息组件或 aiocqhttp 原始消息段传入。若某个平台把“引用消息里的@”只保存在引用内容里，而不作为当前消息的 `At` 段传入，则无法可靠检测。
