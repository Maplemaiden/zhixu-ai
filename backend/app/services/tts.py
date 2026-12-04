"""阿里云百炼 Qwen3-TTS（非实时）合成。

语速：qwen3-tts-flash 服务端不支持 rate，合成后用本地 ffmpeg atempo 变速（音色仍为 Cherry 等）。
缓存：按「模型+音色+语种+语速+正文」内容哈希落盘，命中则不再打云端。
"""
from __future__ import annotations

import asyncio
import hashlib
import subprocess
from contextlib import suppress
from pathlib import Path

import httpx

from app.config import ROOT, get_settings

# 官方单次 text 上限 600 字符；略留余量
_TTS_MAX_CHARS = 580
_CACHE_DIR = ROOT / "backend" / "data" / "tts_cache"
# 当前页口播世代：新的 play 到来时，旧页/预取在打云端前让路
_play_epoch = 0
# 百炼云端合成互斥：连跳时避免 N 路并行把当前页堵到很久
_cloud_lock = asyncio.Lock()
# 正在打的那一路百炼 HTTP；换页时直接 cancel，避免新页干等几十秒
_active_http_task: asyncio.Task | None = None


def bump_play_epoch() -> int:
    global _play_epoch, _active_http_task
    _play_epoch += 1
    task = _active_http_task
    if task is not None and not task.done():
        task.cancel()
    return _play_epoch


def current_play_epoch() -> int:
    return _play_epoch


async def _tts_should_yield(start_epoch: int | None, request) -> None:
    """当前页已换或客户端已断开时，不要再打百炼。"""
    if start_epoch is not None and current_play_epoch() != start_epoch:
        raise RuntimeError("tts-superseded")
    if request is not None and await request.is_disconnected():
        raise RuntimeError("tts-cancelled")


async def _acquire_cloud_lock(start_epoch: int | None, request) -> None:
    """等锁时也要能让路，避免旧请求占着、新页一直挂起。"""
    while True:
        await _tts_should_yield(start_epoch, request)
        try:
            await asyncio.wait_for(_cloud_lock.acquire(), timeout=0.15)
            return
        except asyncio.TimeoutError:
            continue


async def _cancellable_dashscope_post(
    client: httpx.AsyncClient,
    *,
    url: str,
    headers: dict,
    payload: dict,
    start_epoch: int | None,
    request,
) -> httpx.Response:
    """打百炼时可被换页/断连打断，释放锁给当前页。"""
    global _active_http_task
    task = asyncio.create_task(client.post(url, headers=headers, json=payload))
    _active_http_task = task
    try:
        while not task.done():
            await _tts_should_yield(start_epoch, request)
            await asyncio.wait({task}, timeout=0.12)
        return task.result()
    except asyncio.CancelledError as e:
        raise RuntimeError("tts-cancelled") from e
    except Exception:
        if not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await task
        raise
    finally:
        if _active_http_task is task:
            _active_http_task = None

# 知知默认可用音色（产品里可覆写 voice）
VOICE_PRESETS = {
    "Cherry": "芊悦 · 阳光亲切女声",
    "Serena": "苏瑶 · 温柔女声",
    "Ethan": "晨煦 · 温暖男声",
    "Maia": "四月 · 知性温柔女声",
    "Elias": "墨讲师 · 知识讲解",
    "Neil": "阿闻 · 新闻播报男声",
}


def available() -> bool:
    return bool(get_settings().dashscope_api_key.strip())


# 与 frontend/src/utils/speakPlain.js 对齐：页码备注、表格、块公式不直念
# 注意：不要写 (?i)\bP.?\d+ —— 会误删口播里的 p10、p20 等概率符号
_PAGE_REF_RE = (
    r"[（(]\s*PPT\b[^）)]*[）)]"
    r"|PPT\s*第\s*[\d\-–—~\s到至、,，]+页"
    r"|教材(?:实例)?见第\s*\d+\s*页"
    r"|见\s*PPT\s*第\s*[\d\-–—~\s到至、,，]+页"
    r"|教材第\s*\d+\s*页"
    r"|见第\s*\d+\s*页"
    r"|对应教材页码[：:]\s*[PＰ\d、,，\s]+"
    r"|页码\s*[·•]?\s*\d+[·•]?(?:\s*[–\-—至到]\s*[·•]?\s*\d+[·•]?)?"
    r"|(?<![A-Za-z0-9])P\.?\d{3,4}(?!\d)"
)
_OUTLINE_NUM_RE = r"^\s*\d+(?:\.\d+)+\s+"
_HR_RE = r"^\s*-{3,}\s*$"
_TABLE_SEP_RE = r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$"


def _looks_like_table_row(line: str) -> bool:
    import re

    s = str(line or "")
    if "|" not in s:
        return False
    if re.match(_TABLE_SEP_RE, s):
        return True
    cells = [c for c in s.split("|") if c.strip()]
    return len(cells) >= 2


def _replace_markdown_tables(text: str) -> str:
    import re

    lines = str(text or "").splitlines()
    out: list[str] = []
    i = 0
    table_count = 0
    while i < len(lines):
        if _looks_like_table_row(lines[i]):
            while i < len(lines) and (
                _looks_like_table_row(lines[i])
                or re.match(_TABLE_SEP_RE, lines[i])
                or not str(lines[i]).strip()
            ):
                if (
                    not str(lines[i]).strip()
                    and i + 1 < len(lines)
                    and not _looks_like_table_row(lines[i + 1])
                ):
                    break
                i += 1
            table_count += 1
            out.append(
                "表格内容见屏幕，这里不逐格朗读。"
                if table_count == 1
                else "下一张表同样请看屏幕。"
            )
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out)


def _strip_page_refs(text: str) -> str:
    import re

    # 不用 IGNORECASE：否则大写页码规则会误伤小写概率符号 p10
    return re.sub(_PAGE_REF_RE, " ", str(text or ""))


def _strip_inline_math(expr: str) -> str:
    import re

    t = re.sub(r"\\[a-zA-Z]+", " ", str(expr or ""))
    t = re.sub(r"[{}^_\\$]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _plain_text(text: str) -> str:
    """口播纯文本：去页码备注、表格、块公式、Markdown 噪音。"""
    import re

    s = str(text or "")
    if not s.strip():
        return ""

    s = _replace_markdown_tables(s)
    s = re.sub(r"\$\$[\s\S]+?\$\$", "，公式见屏幕，", s)
    s = re.sub(
        r"\$([^$\n]+?)\$",
        lambda m: f" {_strip_inline_math(m.group(1))} " if _strip_inline_math(m.group(1)) else " ",
        s,
    )
    s = _strip_page_refs(s)
    kept: list[str] = []
    for line in s.splitlines():
        if re.match(_HR_RE, line):
            continue
        line = re.sub(r"^\s{0,3}>\s?", "", line)
        line = re.sub(r"^\s*[-*•]\s+", "", line)
        kept.append(line)
    s = "\n".join(kept)
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"[*_~`#|>]", " ", s)
    s = re.sub(r"[（(]\s*[）)]", " ", s)
    s = re.sub(r"(?:，?\s*公式见屏幕\s*，?\s*)+", "，公式见屏幕，", s)
    s = re.sub(
        r"(?:表格内容见屏幕，这里不逐格朗读。\s*|下一张表同样请看屏幕。\s*){2,}",
        "表格内容见屏幕，这里不逐格朗读。",
        s,
    )
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s+([。；;，,、])", r"\1", s)
    s = re.sub(r"([。；;])(?:\s*\1)+", r"\1", s)
    # 只清首尾空白/英文句点；保留中文逗号句号，避免和预合成缓存对不上
    s = re.sub(r"^[.\s]+", "", s)
    s = re.sub(r"[.\s]+$", "", s)
    return s


def reading_title_for_speak(title: str) -> str:
    """讲义小节标题：去掉大纲编号与页码括注。"""
    import re

    t = re.sub(r"^#+\s*", "", str(title or "")).strip()
    t = _strip_page_refs(t)
    t = re.sub(r"[（(]\s*[）)]", " ", t)
    t = re.sub(_OUTLINE_NUM_RE, "", t)
    t = re.sub(r"^\s*[一二三四五六七八九十]+[、.．]\s*", "", t)
    return _plain_text(t)


def reading_body_for_speak(
    text: str,
    *,
    max_len: int = 220,
    omit_title: str = "",
) -> str:
    """讲义正文口播片段：表格/公式改提示，并截断。"""
    import re

    s = str(text or "")
    lines = s.splitlines()
    omit = str(omit_title or "").strip()
    if lines:
        first_as_title = reading_title_for_speak(lines[0])
        if omit and first_as_title and (
            first_as_title == omit
            or omit in first_as_title
            or first_as_title in omit
        ):
            s = "\n".join(lines[1:])
        else:
            # 正文常以「2.1 标题」开头，与口播标题重复
            s = re.sub(
                r"^\s*\d+(?:\.\d+)+\s+[^\n]{0,40}\n?",
                "",
                s,
                count=1,
            )
    if omit:
        s = re.sub(
            r"^\s*" + re.escape(omit) + r"\s*[：:\-—]?\s*",
            "",
            s,
            count=1,
        )
    s = _plain_text(s)
    if omit and s.startswith(omit):
        s = s[len(omit) :].lstrip(" ：:。；;，,")
    # 口播片段里公式提示最多保留一次，避免连念
    if s.count("公式见屏幕") > 1:
        first = True

        def _one(_m: re.Match) -> str:
            nonlocal first
            if first:
                first = False
                return "，公式见屏幕，"
            return "，"

        s = re.sub(r"，?\s*公式见屏幕\s*，?", _one, s)
        s = re.sub(r"\s+", " ", s).strip(" ，、；;")
    if not s:
        return ""
    if len(s) <= max_len:
        return s
    cut = s[:max_len]
    soft = max(cut.rfind("。"), cut.rfind("；"), cut.rfind("，"), cut.rfind("、"))
    if soft >= max_len * 0.45:
        return cut[: soft + 1].strip()
    return cut.strip()


def _chunk_text(text: str, limit: int = _TTS_MAX_CHARS) -> list[str]:
    t = _plain_text(text)
    if not t:
        return []
    if len(t) <= limit:
        return [t]
    chunks: list[str] = []
    buf = ""
    parts = re_split_keep(t)
    for p in parts:
        if not p:
            continue
        if len(p) > limit:
            if buf:
                chunks.append(buf)
                buf = ""
            for i in range(0, len(p), limit):
                chunks.append(p[i : i + limit])
            continue
        if buf and len(buf) + len(p) > limit:
            chunks.append(buf)
            buf = p
        else:
            buf += p
    if buf:
        chunks.append(buf)
    return chunks


def re_split_keep(text: str) -> list[str]:
    import re

    return re.split(r"(?<=[。！？；;!?\n])", text)


def _clamp_rate(rate: float | None, default: float = 1.0) -> float:
    try:
        r = float(default if rate is None else rate)
    except (TypeError, ValueError):
        r = default
    return max(0.5, min(2.0, round(r, 2)))


def content_cache_key(
    piece: str,
    *,
    voice: str,
    language_type: str,
    rate: float,
    model: str,
) -> str:
    """与前端 plainForTts 对齐后的正文 → 稳定文件名哈希。"""
    raw = f"{model}|{voice}|{language_type}|{rate:.2f}|{piece}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:24]


def _cache_paths_for_key(key: str, rate: float) -> list[Path]:
    """可能的命中文件（按优先顺序）。"""
    need_rate = abs(float(rate) - 1.0) >= 0.03
    if need_rate:
        return [_CACHE_DIR / f"h_{key}_r{rate}.mp3"]
    return [
        _CACHE_DIR / f"h_{key}.wav",
        _CACHE_DIR / f"h_{key}.mp3",
        _CACHE_DIR / f"h_{key}_r{rate}.mp3",
    ]


def lookup_cached_url(
    piece: str,
    *,
    voice: str,
    language_type: str,
    rate: float,
    model: str,
) -> str | None:
    key = content_cache_key(piece, voice=voice, language_type=language_type, rate=rate, model=model)
    for path in _cache_paths_for_key(key, rate):
        if path.is_file() and path.stat().st_size > 0:
            return f"/tts/file/{path.name}"
    return None


def _ffmpeg_exe() -> str:
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as e:
        raise RuntimeError("未安装 imageio-ffmpeg，无法本地调语速") from e


async def _download_bytes(client: httpx.AsyncClient, url: str) -> bytes:
    res = await client.get(url, timeout=60.0, follow_redirects=True)
    res.raise_for_status()
    return res.content


def _atempo_file(src: Path, dst: Path, rate: float) -> None:
    """用 ffmpeg atempo 变速（不改变音高）。rate∈[0.5,2]。"""
    exe = _ffmpeg_exe()
    cmd = [
        exe,
        "-y",
        "-i",
        str(src),
        "-filter:a",
        f"atempo={rate}",
        "-vn",
        str(dst),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not dst.is_file():
        err = (proc.stderr or proc.stdout or "").strip()[-400:]
        raise RuntimeError(f"本地变速失败：{err or 'unknown'}")


def _guess_audio_ext(url: str, raw: bytes) -> str:
    u = (url or "").lower()
    if ".wav" in u:
        return ".wav"
    if ".mp3" in u:
        return ".mp3"
    if raw.startswith(b"ID3") or raw[:2] == b"\xff\xfb":
        return ".mp3"
    if raw[:4] == b"RIFF":
        return ".wav"
    return ".mp3"


async def _cache_local_audio(
    client: httpx.AsyncClient,
    remote_url: str,
    rate: float,
    *,
    cache_key: str,
) -> tuple[str, str]:
    """下载远端音频并写入内容哈希文件名。返回 (/tts/file/…, rate_mode)。"""
    _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    # 并发下先再查一次，避免重复下载
    for path in _cache_paths_for_key(cache_key, rate):
        if path.is_file() and path.stat().st_size > 0:
            return f"/tts/file/{path.name}", "content_cache"

    raw = await _download_bytes(client, remote_url)
    need_rate = abs(float(rate) - 1.0) >= 0.03
    if not need_rate:
        ext = _guess_audio_ext(remote_url, raw)
        dst = _CACHE_DIR / f"h_{cache_key}{ext}"
        tmp = _CACHE_DIR / f".tmp_{cache_key}{ext}"
        tmp.write_bytes(raw)
        tmp.replace(dst)
        return f"/tts/file/{dst.name}", "local_cache"

    src = _CACHE_DIR / f".tmp_{cache_key}_src.mp3"
    dst = _CACHE_DIR / f"h_{cache_key}_r{rate}.mp3"
    src.write_bytes(raw)
    try:
        _atempo_file(src, dst, rate)
    finally:
        try:
            src.unlink(missing_ok=True)
        except OSError:
            pass
    return f"/tts/file/{dst.name}", "local_atempo"


async def synthesize(
    text: str,
    *,
    voice: str | None = None,
    language_type: str | None = None,
    rate: float | None = None,
    start_epoch: int | None = None,
    request=None,
    skip_lock: bool = False,
) -> dict:
    """合成一段文本，返回可播放的 audio_url。命中内容缓存时不打云端。"""
    settings = get_settings()
    api_key = settings.dashscope_api_key.strip()
    if not api_key:
        raise RuntimeError("未配置 DASHSCOPE_API_KEY")

    pieces = _chunk_text(text)
    if not pieces:
        raise ValueError("合成文本为空")

    use_voice = (voice or settings.tts_voice or "Cherry").strip() or "Cherry"
    use_lang = (language_type or settings.tts_language_type or "Chinese").strip() or "Chinese"
    use_rate = _clamp_rate(rate, settings.tts_rate)
    model = settings.tts_model or "qwen3-tts-flash"

    # 先全部查本地：全命中则不建 httpx，避免句间再卡 200～1500ms
    urls: list[str] = []
    rate_mode = "content_cache"
    cache_hits = 0
    synthesized = 0
    missing: list[tuple[int, str, str]] = []  # index, piece, key
    for piece in pieces:
        key = content_cache_key(
            piece,
            voice=use_voice,
            language_type=use_lang,
            rate=use_rate,
            model=model,
        )
        hit = lookup_cached_url(
            piece,
            voice=use_voice,
            language_type=use_lang,
            rate=use_rate,
            model=model,
        )
        if hit:
            urls.append(hit)
            cache_hits += 1
        else:
            urls.append("")  # placeholder
            missing.append((len(urls) - 1, piece, key))

    if not missing:
        return {
            "ok": True,
            "model": model,
            "voice": use_voice,
            "language_type": use_lang,
            "rate": use_rate,
            "rate_mode": "content_cache",
            "cache_hits": cache_hits,
            "synthesized": 0,
            "audio_url": urls[0],
            "audio_urls": urls,
            "expires_at": None,
            "chars": sum(len(x) for x in pieces),
            "chunks": len(pieces),
        }

    locked = False
    if not skip_lock:
        await _acquire_cloud_lock(start_epoch, request)
        locked = True
    try:
        await _tts_should_yield(start_epoch, request)
        # 进锁后再查一次缓存：前面并行请求可能刚写完
        still_missing: list[tuple[int, str, str]] = []
        for idx, piece, key in missing:
            hit = lookup_cached_url(
                piece,
                voice=use_voice,
                language_type=use_lang,
                rate=use_rate,
                model=model,
            )
            if hit:
                urls[idx] = hit
                cache_hits += 1
            else:
                still_missing.append((idx, piece, key))
        missing = still_missing
        if missing:
            async with httpx.AsyncClient(timeout=60.0) as client:
                for idx, piece, key in missing:
                    await _tts_should_yield(start_epoch, request)
                    payload = {
                        "model": model,
                        "input": {
                            "text": piece,
                            "voice": use_voice,
                            "language_type": use_lang,
                        },
                    }
                    res = await _cancellable_dashscope_post(
                        client,
                        url=settings.dashscope_tts_url,
                        headers={
                            "Authorization": f"Bearer {api_key}",
                            "Content-Type": "application/json",
                        },
                        payload=payload,
                        start_epoch=start_epoch,
                        request=request,
                    )
                    data = res.json() if res.content else {}
                    if res.status_code >= 400:
                        msg = (
                            data.get("message")
                            or data.get("code")
                            or data.get("detail")
                            or res.text
                            or f"HTTP {res.status_code}"
                        )
                        raise RuntimeError(f"百炼 TTS 失败：{msg}")
                    audio = (data.get("output") or {}).get("audio") or {}
                    url = audio.get("url") or ""
                    if not url:
                        url = (data.get("output") or {}).get("audio_url") or ""
                    if not url:
                        raise RuntimeError(f"百炼 TTS 未返回音频地址：{data}")
                    url, rate_mode = await _cache_local_audio(client, url, use_rate, cache_key=key)
                    urls[idx] = url
                    synthesized += 1
                    await _tts_should_yield(start_epoch, request)
    finally:
        if locked and _cloud_lock.locked():
            _cloud_lock.release()

    if cache_hits and not synthesized:
        rate_mode = "content_cache"
    elif synthesized and not cache_hits:
        pass  # keep local_cache / local_atempo from last write
    elif cache_hits and synthesized:
        rate_mode = "mixed"

    return {
        "ok": True,
        "model": model,
        "voice": use_voice,
        "language_type": use_lang,
        "rate": use_rate,
        "rate_mode": rate_mode,
        "cache_hits": cache_hits,
        "synthesized": synthesized,
        "audio_url": urls[0],
        "audio_urls": urls,
        "expires_at": None,
        "chars": sum(len(x) for x in pieces),
        "chunks": len(pieces),
    }


def resolve_cached_file(name: str) -> Path | None:
    """仅允许缓存目录内的安全文件名。"""
    if not name or "/" in name or "\\" in name or ".." in name:
        return None
    path = (_CACHE_DIR / name).resolve()
    try:
        path.relative_to(_CACHE_DIR.resolve())
    except ValueError:
        return None
    if path.is_file():
        return path
    return None
