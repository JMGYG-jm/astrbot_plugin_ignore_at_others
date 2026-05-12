import sys
from typing import Any

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star, register
from astrbot.api.message_components import At, AtAll


@register(
    "ignore_at_others",
    "JMGYG",
    "独立的群聊@他人消息过滤插件，避免机器人插入别人之间的对话",
    "1.0.0",
)
class IgnoreAtOthers(Star):
    def __init__(self, context: Context, config: Any = None):
        super().__init__(context)
        self.config = config or {}
        self.enable_plugin = self._config_get("enable_plugin", True)
        self.enabled_groups = [
            str(group) for group in self._config_get("enabled_groups", [])
        ]
        self.enable_ignore_at_others = self._config_get(
            "enable_ignore_at_others", True
        )
        self.ignore_at_others_mode = self._config_get(
            "ignore_at_others_mode", "allow_with_bot"
        )
        self.enable_ignore_at_all = self._config_get("enable_ignore_at_all", True)
        self.block_downstream_handlers = self._config_get(
            "block_downstream_handlers", True
        )
        self.debug_mode = self._config_get("enable_debug_log", False)

        logger.info(
            f"ignore_at_others 已加载: mode={self.ignore_at_others_mode}, "
            f"ignore_at_all={self.enable_ignore_at_all}, "
            f"block={self.block_downstream_handlers}"
        )

    @filter.event_message_type(
        filter.EventMessageType.GROUP_MESSAGE, priority=sys.maxsize - 1
    )
    async def filter_group_at_others(self, event: AstrMessageEvent):
        self._reload_runtime_config()

        if not self.enable_plugin:
            return

        if not self._is_enabled_group(event):
            return

        reason = self._get_filter_reason(event)
        if not reason:
            return

        if self.debug_mode:
            logger.info(f"[ignore_at_others] 命中过滤: {reason}")

        self._apply_llm_block(event)

    def _config_get(self, key: str, default: Any) -> Any:
        if hasattr(self.config, "get"):
            return self.config.get(key, default)
        return default

    def _is_enabled_group(self, event: AstrMessageEvent) -> bool:
        if event.is_private_chat():
            return False

        if not self.enabled_groups:
            return True

        group_id = self._safe_get_group_id(event)
        enabled = group_id in self.enabled_groups
        if self.debug_mode and not enabled:
            logger.info(f"[ignore_at_others] 群 {group_id} 未在启用列表中")
        return enabled

    def _get_filter_reason(self, event: AstrMessageEvent) -> str:
        bot_id = str(event.get_self_id())
        at_info = self._detect_at_info(event, bot_id)

        if self.enable_ignore_at_all and at_info["has_at_all"]:
            return "@全体成员"

        if not self.enable_ignore_at_others:
            return ""

        has_at_others = at_info["has_at_others"]
        has_at_bot = at_info["has_at_bot"]

        if not has_at_others:
            return ""

        if self.ignore_at_others_mode == "strict":
            return "@其他人(strict)"

        if self.ignore_at_others_mode == "allow_with_bot" and not has_at_bot:
            return "@其他人但未@机器人(allow_with_bot)"

        return ""

    def _detect_at_info(self, event: AstrMessageEvent, bot_id: str) -> dict[str, bool]:
        result = {"has_at_bot": False, "has_at_others": False, "has_at_all": False}

        messages = self._safe_get_messages(event)
        for component in messages:
            if isinstance(component, AtAll):
                result["has_at_all"] = True
                continue

            if not isinstance(component, At):
                continue

            qq_value = str(getattr(component, "qq", ""))
            self._mark_at_result(result, qq_value, bot_id)

        if not any(result.values()):
            raw_result = self._detect_at_from_raw_message(event, bot_id)
            result.update(
                {
                    key: result[key] or raw_result[key]
                    for key in ("has_at_bot", "has_at_others", "has_at_all")
                }
            )

        if self.debug_mode:
            logger.info(
                f"[ignore_at_others] at检测结果: "
                f"bot={result['has_at_bot']}, "
                f"others={result['has_at_others']}, "
                f"all={result['has_at_all']}"
            )

        return result

    def _detect_at_from_raw_message(
        self, event: AstrMessageEvent, bot_id: str
    ) -> dict[str, bool]:
        result = {"has_at_bot": False, "has_at_others": False, "has_at_all": False}

        try:
            raw_event = getattr(event.message_obj, "raw_message", None)
            if not raw_event:
                return result

            raw_message = self._get_raw_message_segments(raw_event)
            if not isinstance(raw_message, list):
                return result

            for segment in raw_message:
                seg_type = self._segment_get(segment, "type")
                seg_data = self._segment_get(segment, "data") or {}
                if seg_type != "at":
                    continue

                qq_value = str(self._segment_get(seg_data, "qq") or "")
                self._mark_at_result(result, qq_value, bot_id)

        except Exception as e:
            if self.debug_mode:
                logger.info(f"[ignore_at_others] 原始消息at检测失败: {e}")

        return result

    def _mark_at_result(self, result: dict[str, bool], qq_value: str, bot_id: str):
        if not qq_value:
            return

        if qq_value.lower() == "all":
            result["has_at_all"] = True
        elif qq_value == bot_id:
            result["has_at_bot"] = True
        else:
            result["has_at_others"] = True

    def _safe_get_messages(self, event: AstrMessageEvent) -> list[Any]:
        try:
            messages = event.get_messages()
            if messages:
                return list(messages)
        except Exception:
            pass

        message_obj = getattr(event, "message_obj", None)
        messages = getattr(message_obj, "message", None)
        if messages:
            return list(messages)

        return []

    def _safe_get_group_id(self, event: AstrMessageEvent) -> str:
        try:
            return str(event.get_group_id())
        except Exception:
            return ""

    def _block_event(self, event: AstrMessageEvent):
        self._apply_llm_block(event)

    def _apply_llm_block(self, event: AstrMessageEvent):
        # 只禁止默认 LLM，不阻止命令/其他插件继续处理
        try:
            event.should_call_llm(True)
        except Exception:
            try:
                event.call_llm = True
            except Exception:
                pass

    def _reload_runtime_config(self):
        self.enable_plugin = self._config_get("enable_plugin", True)
        self.enabled_groups = [
            str(group) for group in self._config_get("enabled_groups", [])
        ]
        self.enable_ignore_at_others = self._config_get(
            "enable_ignore_at_others", True
        )
        self.ignore_at_others_mode = self._config_get(
            "ignore_at_others_mode", "allow_with_bot"
        )
        self.enable_ignore_at_all = self._config_get("enable_ignore_at_all", True)
        self.block_downstream_handlers = self._config_get(
            "block_downstream_handlers", True
        )
        self.debug_mode = self._config_get("enable_debug_log", False)

    def _get_raw_message_segments(self, raw_event: Any) -> Any:
        if hasattr(raw_event, "message"):
            return raw_event.message
        if isinstance(raw_event, dict):
            return raw_event.get("message", [])
        return []

    def _segment_get(self, value: Any, key: str) -> Any:
        if isinstance(value, dict):
            return value.get(key)

        try:
            return value[key]
        except (KeyError, TypeError, AttributeError):
            return None
