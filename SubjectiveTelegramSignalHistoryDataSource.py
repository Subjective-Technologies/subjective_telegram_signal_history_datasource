import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from subjective_abstract_data_source_package import SubjectiveDataSource

from trading_contracts.plugin_support import icon_for
from trading_contracts.signal import SignalEvent


class SubjectiveTelegramSignalHistoryDataSource(SubjectiveDataSource):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

    @classmethod
    def connection_schema(cls):
        return {
            "api_id": {"type": "password", "label": "Telegram API ID"},
            "api_hash": {"type": "password", "label": "Telegram API Hash"},
            "session_path": {"type": "file_path", "label": "Session Path"},
            "history_limit": {"type": "int", "label": "Messages Per Channel", "default": 100, "min": 1},
        }

    @classmethod
    def request_schema(cls):
        return {
            "channels": {"type": "array", "label": "Telegram Channels", "required": True},
            "messages": {"type": "array", "label": "Injected Historical Messages"},
            "history_limit": {"type": "int", "label": "Messages Per Channel", "min": 1},
        }

    @classmethod
    def output_schema(cls):
        return {
            "signals": {"type": "array", "label": "Historical Raw Signals"},
            "count": {"type": "int", "label": "Signal Count"},
            "channels": {"type": "array", "label": "Channels Read"},
            "error": {"type": "text", "label": "Error"},
        }

    @classmethod
    def icon(cls):
        return icon_for(__file__)

    @staticmethod
    def _channels(value):
        if isinstance(value, str):
            value = value.replace(",", "\n").splitlines()
        if not isinstance(value, (list, tuple, set)):
            value = [value] if value else []
        return list(dict.fromkeys(str(item).strip() for item in value if str(item).strip()))

    @staticmethod
    def _event(message, fallback_channel=""):
        if isinstance(message, str):
            message = {"text": message}
        return SignalEvent(
            text=str(message.get("text", "")),
            channel=str(message.get("channel") or fallback_channel),
            ts=str(message.get("ts", "")),
        ).to_dict()

    def run(self, request):
        request = request or {}
        channels = self._channels(request.get("channels"))
        messages = request.get("messages")
        if messages is not None:
            signals = [self._event(message) for message in messages]
            read_channels = list(dict.fromkeys(item["channel"] for item in signals if item["channel"])) or channels
            return {"signals": signals, "count": len(signals), "channels": read_channels, "error": ""}
        if not channels:
            return {"signals": [], "count": 0, "channels": [], "error": "channels are required"}
        api_id, api_hash = self._connection.get("api_id"), self._connection.get("api_hash")
        if not api_id or not api_hash:
            return {"signals": [], "count": 0, "channels": channels, "error": "Telegram credentials are required"}
        try:
            from telethon.sync import TelegramClient

            limit = max(1, int(request.get("history_limit", self._connection.get("history_limit", 100))))
            session_path = self._connection.get("session_path", "subjective_telegram_history")
            signals = []
            with TelegramClient(session_path, int(api_id), api_hash) as client:
                for channel in channels:
                    for message in client.iter_messages(channel, limit=limit):
                        text = str(getattr(message, "message", "") or getattr(message, "raw_text", ""))
                        if not text:
                            continue
                        timestamp = getattr(message, "date", None)
                        signals.append(self._event({"text": text, "channel": channel, "ts": timestamp.isoformat() if timestamp else ""}))
            return {"signals": signals, "count": len(signals), "channels": channels, "error": ""}
        except Exception as exc:
            return {"signals": [], "count": 0, "channels": channels, "error": str(exc)}
