"""Real media provider backed by the `mcode-tools` Matrix connector.

Every remote call is a subprocess invocation of the CLI with the payload written to a
JSON file (`--args-file`) -- never a shell string -- so prompts and URLs cannot break
out of the argument list.

The CLI answers with a JSON array envelope such as `[{"type": "text", "text": "{...}"}]`;
:meth:`MatrixMediaProvider._unwrap` peels that envelope off.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Iterable

from .provider import (
    MODEL_SPECS,
    MediaParameterError,
    MediaProviderError,
    ModelSpec,
    get_model_spec,
    validate_video_params,
)

logger = logging.getLogger(__name__)

SUBMIT_VIDEO_TOOL = "connector__matrix__submit_video_generation"
QUERY_VIDEO_TOOL = "connector__matrix__query_video_generation"
GENERATE_IMAGE_TOOL = "connector__matrix__generate_image"
SPEECH_TOOL = "connector__matrix__synthesize_speech"

_STATUS_ALIASES = {
    "queued": "queued",
    "pending": "queued",
    "running": "running",
    "processing": "running",
    "in_progress": "running",
    "succeeded": "succeeded",
    "success": "succeeded",
    "completed": "succeeded",
    "done": "succeeded",
    "failed": "failed",
    "failure": "failed",
    "error": "failed",
    "cancelled": "cancelled",
    "canceled": "cancelled",
}


def _iter_dicts(payload: Any) -> Iterable[dict]:
    """Yield every dict inside a nested JSON structure."""
    if isinstance(payload, dict):
        yield payload
        for value in payload.values():
            yield from _iter_dicts(value)
    elif isinstance(payload, list):
        for item in payload:
            yield from _iter_dicts(item)


def _find_key(payload: Any, key: str) -> Any:
    """Depth-first search for the first occurrence of `key`."""
    for node in _iter_dicts(payload):
        if key in node and node[key] not in (None, ""):
            return node[key]
    return None


def _reference_item(item: Any, field_name: str, *, needs_duration: bool = False) -> dict:
    """Normalise one reference entry into the shape the connector expects.

    Reference videos must declare their real duration, otherwise the connector
    rejects the whole submission -- so a bare URL is refused with a clear message
    instead of failing on the remote side.
    """
    if isinstance(item, dict):
        payload = {str(key): value for key, value in item.items() if value is not None}
    elif isinstance(item, str):
        payload = {"url": item}
    else:
        raise MediaParameterError(f"{field_name} 的元素必须是 URL 字符串或字典：{item!r}")
    if needs_duration and "duration_seconds" not in payload:
        raise MediaParameterError(
            f"{field_name} 的每一项都必须带 duration_seconds（真实秒数），"
            "否则接口会拒绝整次提交"
        )
    if "url" not in payload:
        raise MediaParameterError(f"{field_name} 的元素缺少 url：{item!r}")
    return payload


class MatrixMediaProvider:
    """Media provider that talks to the Matrix connector through the mcode-tools CLI."""

    def __init__(
        self,
        *,
        cli: str | None = None,
        timeout: int | None = None,
        work_dir: Path | str | None = None,
    ) -> None:
        from ..config import get_settings

        settings = get_settings()
        self.cli = cli or settings.matrix_cli
        self.timeout = int(timeout if timeout is not None else settings.matrix_timeout)
        self.work_dir = Path(work_dir) if work_dir else settings.work_path() / "matrix"
        self.work_dir.mkdir(parents=True, exist_ok=True)

    # -- CLI plumbing ---------------------------------------------------------------

    def _run_cli(self, args: list[str], *, retries: int = 0, purpose: str = "") -> str:
        """Run the CLI and return stdout.

        `retries` stays at 0 for paid submissions: a timeout does not prove the task was
        rejected, so a blind retry could double-charge. Read-only calls may retry.
        """
        attempt = 0
        last_error = ""
        while attempt <= retries:
            attempt += 1
            try:
                proc = subprocess.run(
                    [self.cli, *args],
                    capture_output=True,
                    text=True,
                    timeout=self.timeout,
                    cwd=str(self.work_dir),
                )
            except subprocess.TimeoutExpired as exc:
                last_error = f"命令超时（>{self.timeout}s）：{' '.join(args)}"
                logger.warning("%s：%s", purpose or args[0], last_error)
            except FileNotFoundError as exc:
                raise MediaProviderError(
                    f"找不到 CLI {self.cli!r}，请确认已安装 mcode-tools：{exc}"
                ) from exc
            else:
                if proc.returncode == 0:
                    return proc.stdout
                last_error = (
                    f"命令退出码 {proc.returncode}（{' '.join(args)}）："
                    f"{(proc.stderr or proc.stdout or '').strip()[-500:]}"
                )
                logger.warning("%s：%s", purpose or args[0], last_error)
            if attempt <= retries:
                logger.info("%s：第 %d 次重试", purpose or args[0], attempt)
        raise MediaProviderError(f"{purpose or args[0]} 失败：{last_error}")

    def _call_connector(self, tool_name: str, payload: dict, *, retries: int = 0) -> Any:
        """Call a connector tool with the payload passed through a JSON file."""
        args_file = self._write_args_file(payload)
        try:
            stdout = self._run_cli(
                ["connector", "call", tool_name, "--args-file", str(args_file)],
                retries=retries,
                purpose=f"调用 {tool_name}",
            )
        finally:
            args_file.unlink(missing_ok=True)
        return self._unwrap(stdout)

    def _write_args_file(self, payload: dict) -> Path:
        fd, name = tempfile.mkstemp(prefix="matrix-args-", suffix=".json", dir=str(self.work_dir))
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False)
        return Path(name)

    @staticmethod
    def _unwrap(stdout: str) -> Any:
        """Unwrap the CLI envelope into the inner JSON value.

        The CLI may print `[{"type": "text", "text": "{...}"}]`, a bare object, or plain
        text; all three have to end up as something the caller can inspect.
        """
        text = (stdout or "").strip()
        if not text:
            return {}
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            start = min(
                (pos for pos in (text.find("["), text.find("{")) if pos >= 0),
                default=-1,
            )
            if start < 0:
                return {"text": text}
            try:
                parsed, _ = json.JSONDecoder().raw_decode(text[start:])
            except json.JSONDecodeError as exc:
                raise MediaProviderError(f"无法解析 CLI 返回的 JSON：{exc}") from exc

        if isinstance(parsed, list):
            for item in parsed:
                if isinstance(item, dict) and item.get("type") == "text":
                    inner = item.get("text")
                    try:
                        return json.loads(inner) if isinstance(inner, str) else inner
                    except json.JSONDecodeError:
                        return {"text": inner}
            if parsed and all(isinstance(item, dict) for item in parsed):
                return parsed
            return parsed
        return parsed

    # -- MediaProvider --------------------------------------------------------------

    def submit_video(
        self,
        *,
        model: str,
        prompt: str,
        duration: int,
        ratio: str | None = None,
        resolution: str | None = None,
        reference_type: str | None = None,
        input_image_url: str | None = None,
        reference_images: list[str | dict] | None = None,
        reference_videos: list[str | dict] | None = None,
        reference_audios: list[str | dict] | None = None,
    ) -> str:
        """Submit one paid video task. Never retried automatically."""
        spec = validate_video_params(
            model=model,
            prompt=prompt,
            duration=duration,
            resolution=resolution,
            ratio=ratio,
            reference_type=reference_type,
            has_input_image=bool(input_image_url),
            reference_images=reference_images or (),
            reference_videos=reference_videos or (),
            reference_audios=reference_audios or (),
        )

        payload: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "duration": duration,
        }
        if resolution:
            payload["resolution"] = resolution
        # Hailuo-2.3 rejects the ratio field entirely (additionalProperties=false).
        if ratio and spec.supports_ratio:
            payload["ratio"] = ratio
        if input_image_url:
            payload["input_image"] = {"url": input_image_url}
            if reference_type:
                payload["reference_type"] = reference_type
                if reference_type == "last_frame":
                    # The last frame mode wants the ending frame on its own field
                    # next to the opening frame.
                    payload["last_frame_image"] = {"url": input_image_url}
        if reference_images:
            payload["reference_images"] = [
                _reference_item(item, "reference_images") for item in reference_images
            ]
        if reference_videos:
            payload["reference_videos"] = [
                _reference_item(item, "reference_videos", needs_duration=True)
                for item in reference_videos
            ]
        if reference_audios:
            payload["reference_audios"] = [
                _reference_item(item, "reference_audios") for item in reference_audios
            ]

        logger.info(
            "提交视频任务：model=%s duration=%s resolution=%s ratio=%s",
            model,
            duration,
            resolution,
            payload.get("ratio", "-"),
        )
        result = self._call_connector(SUBMIT_VIDEO_TOOL, payload)
        task_id = _find_key(result, "task_id") or _find_key(result, "id")
        if not task_id:
            raise MediaProviderError(f"提交视频任务后没有拿到 task_id，返回内容：{result!r}")
        return str(task_id)

    def query_video(self, task_id: str, model: str) -> dict:
        """Poll one task. Safe to retry: it never creates a new task."""
        get_model_spec(model)
        result = self._call_connector(
            QUERY_VIDEO_TOOL,
            {"task_id": task_id, "model": model},
            retries=2,
        )
        raw_status = _find_key(result, "status") or _find_key(result, "state") or ""
        status = _STATUS_ALIASES.get(str(raw_status).strip().lower(), "running")
        node_id = _find_key(result, "node_id")
        error = ""
        if status in ("failed", "cancelled"):
            error = str(
                _find_key(result, "error")
                or _find_key(result, "failure_reason")
                or _find_key(result, "message")
                or "provider 未给出失败原因"
            )
        return {
            "status": status,
            "node_id": str(node_id) if node_id else "",
            "error": error,
            "task_id": task_id,
        }

    def generate_image(self, *, prompt: str, aspect_ratio: str = "3:4") -> str:
        if not prompt.strip():
            raise MediaParameterError("图片 prompt 不能为空")
        payload = {
            "requests": [
                {
                    "prompt": prompt,
                    "aspect_ratio": aspect_ratio,
                    "output_format": "jpeg",
                }
            ]
        }
        result = self._call_connector(GENERATE_IMAGE_TOOL, payload)
        success_items = _find_key(result, "success_items")
        node_id = None
        if isinstance(success_items, list) and success_items:
            first = success_items[0]
            if isinstance(first, dict):
                node_id = first.get("node_id")
        node_id = node_id or _find_key(result, "node_id")
        if not node_id:
            raise MediaProviderError(f"生成图片后没有拿到 node_id，返回内容：{result!r}")
        return str(node_id)

    def get_asset_url(self, node_id: str) -> str:
        stdout = self._run_cli(
            ["get_asset_url", str(node_id)],
            retries=2,
            purpose=f"获取资源地址 {node_id}",
        )
        result = self._unwrap(stdout)
        url = _find_key(result, "download_url") or _find_key(result, "url")
        if not url:
            raise MediaProviderError(f"没有拿到资源地址，node_id={node_id}，返回：{result!r}")
        return str(url)

    def download(self, url: str, dest_path: str | Path) -> str:
        import httpx

        dest = Path(dest_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
                with client.stream("GET", url) as response:
                    response.raise_for_status()
                    with dest.open("wb") as handle:
                        for chunk in response.iter_bytes():
                            handle.write(chunk)
        except Exception as exc:  # noqa: BLE001 - re-raised with download context
            raise MediaProviderError(f"下载资源失败（url={url}）：{exc}") from exc
        if not dest.exists() or dest.stat().st_size == 0:
            raise MediaProviderError(f"下载资源失败，得到空文件：{dest}")
        return str(dest)

    def synthesize_speech(
        self,
        text: str,
        *,
        voice_id: str | None = None,
        speed: float | None = None,
    ) -> str:
        """Optional TTS fallback, used when a model has no native audio track."""
        if not text.strip():
            raise MediaParameterError("TTS 文本不能为空")
        payload: dict[str, Any] = {"text": text}
        if voice_id:
            payload["voice_id"] = voice_id
        if speed is not None:
            payload["speed"] = speed
        result = self._call_connector(SPEECH_TOOL, payload)
        node_id = _find_key(result, "node_id")
        if not node_id:
            raise MediaProviderError(f"TTS 未返回 node_id，返回内容：{result!r}")
        return str(node_id)


def model_catalogue() -> list[dict[str, Any]]:
    """Human readable dump of the capability table (used by the API layer and docs)."""
    rows = []
    for name, spec in MODEL_SPECS.items():
        rows.append(
            {
                "model": name,
                "duration": spec.allowed_durations
                or tuple(range(spec.duration_min, spec.duration_max + 1)),
                "resolutions": spec.resolutions,
                "supports_ratio": spec.supports_ratio,
                "prompt_max_chars": spec.prompt_max_chars,
                "reference_types": spec.reference_types,
                "supports_multimodal_refs": spec.supports_multimodal_refs,
                "notes": spec.notes,
            }
        )
    return rows
